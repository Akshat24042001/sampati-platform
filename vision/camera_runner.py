"""One camera: source to pipeline to rules to the store (blueprint 3.2, 8; D26)."""

from __future__ import annotations

import asyncio
import logging
import uuid
from collections.abc import Callable, Iterable, Sequence
from dataclasses import replace
from datetime import UTC, datetime, tzinfo
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

import numpy as np
from numpy.typing import NDArray

from contracts.rules import THING_MEASURES, Firing, RuleDef
from contracts.vision import VISION_HEARTBEAT_SECONDS, Box, CameraHealth, HealthReason, ZoneCount, ZoneDef
from vision.blur import blur_heads, save_jpeg
from vision.catchup.store import CatchupStore
from vision.clock import FakeClock
from vision.debug_frame import DetectionWriter, detection_path
from vision.detect.base import Detector
from vision.detect.person_filter import PersonFilter, PersonLimits, look
from vision.health.blocked import BlockedConfig, BlockedWatch
from vision.health.checker import HealthChecker
from vision.measures import MeasureInput
from vision.measures.still_watch import StillConfig, StillCounts, StillSet
from vision.pipeline import FrameResult, Pipeline
from vision.ppe.checker import KitCounts, PpeChecker
from vision.ppe.hub import PpeHub
from vision.ppe.watch import kit_wants
from vision.rules.engine import RuleEngine
from vision.setup_reader import DEFAULT_TIMEZONE, CameraSetup
from vision.sources.base import Frame, VideoSource
from vision.store import Store, explanation_payload, incident_row
from vision.strip import StripConfig, StripFrame, StripKeeper, save_strip
from vision.track.bytetrack import ByteTrackTracker, TrackConfig
from vision.training.collector import Collector
from vision.zones.counter import ZoneCounter, split_ignored
from vision.zones.things import ThingSet

log = logging.getLogger(__name__)

VIEWS_DIR = "views"
# One zone sample and one watermark save at least this often, in frame time (blueprint 6.1, R55).
SAVE_EVERY_SECONDS = VISION_HEARTBEAT_SECONDS


def narrow_rules(rules: Sequence[RuleDef], camera_id: str, zone_ids: set[str]) -> list[RuleDef]:
    """Keep only this camera's zones and camera in each rule. A rule left with none is dropped."""
    out: list[RuleDef] = []
    for rule in rules:
        zones = tuple(z for z in rule.zone_ids if z in zone_ids)
        cams = tuple(c for c in rule.camera_ids if c == camera_id)
        if zones or cams:
            out.append(rule.model_copy(update={"zone_ids": zones, "camera_ids": cams}))
    return out


def site_zone(name: str) -> tzinfo:
    """The site time zone for rule windows (D42). An unknown name falls back to UTC, logged."""
    try:
        return ZoneInfo(name)
    except (ZoneInfoNotFoundError, ValueError):
        log.warning("time zone %s not known, rule windows use UTC", name)
        return UTC


def _to_blur(res: FrameResult) -> list[Box]:
    """Everyone followed, and everyone the model saw, counted or not."""
    return [*(t.box for t in res.tracks), *res.heads]


def _key(rule_id: str, subject: str) -> tuple[str, str]:
    return str(uuid.UUID(rule_id)), str(uuid.UUID(subject))


class CameraRunner:
    def __init__(
        self,
        camera: CameraSetup,
        site_id: uuid.UUID,
        zones: Sequence[ZoneDef],
        zone_smoothing: dict[str, float],
        rules: Sequence[RuleDef],
        store: Store | CatchupStore,
        media_dir: Path,
        detector: Detector,
        detection_dir: Path | None = None,
        ppe: PpeHub | None = None,
        zone_hold: dict[str, float] | None = None,
        site_timezone: str = DEFAULT_TIMEZONE,
    ) -> None:
        self.camera = camera
        self._cam_id = str(camera.camera_id)
        self._site = site_id
        self._store = store
        self._media = media_dir
        self._people = PersonFilter(detector, camera.people)  # the model may be shared
        self._people.blur = camera.head_blur
        self._detector: Detector = self._people
        # Ignore areas (D47) only remove people; they are not counted, watched or written as zones.
        counted, self._ignore = split_ignored(zones)
        zones = counted
        self._zones = list(zones)
        self._smoothing = zone_smoothing
        self._clock = FakeClock(camera.created_at)
        self._engine = RuleEngine(
            narrow_rules(rules, self._cam_id, {z.zone_id for z in zones}),
            self._clock,
            site_zone(site_timezone),
        )
        self._timezone = site_timezone
        self._health = HealthChecker(self._cam_id, camera.health)
        # The normal view of the camera, to notice something in front of it (D70). A catch-up only reads it.
        self._blocked = BlockedWatch(
            camera.blocked,
            media_dir / VIEWS_DIR / f"{self._cam_id}.npz",
            save=not isinstance(store, CatchupStore),
        )
        self._tracker = ByteTrackTracker.for_camera(camera.track, camera.checks_per_second)
        self._still = StillSet(camera.still, self.rules)
        self._strip = StripKeeper(camera.strip)
        self._hold = zone_hold or {}
        self._counters = [
            ZoneCounter(z, zone_smoothing[z.zone_id], self._hold.get(z.zone_id, 0.0)) for z in zones
        ]
        self._owned = [z for z in zones if z.camera_ids[0] == self._cam_id]
        # Safety kit (D38): zones and item sets named by `people_missing_ppe` rules.
        self._ppe = None if ppe is None else PpeChecker(ppe)
        self._kit = kit_wants(self.rules)
        self._things = ThingSet(self._owned, zone_smoothing)
        self._pipeline = Pipeline(
            None,
            self._health,
            self._detector,
            self._tracker,
            self._counters,
            self._ignore,
            self.wants_things,
            self._blocked,
        )
        self._open: set[tuple[str, str]] = set()
        self._detection = (
            None
            if detection_dir is None
            else DetectionWriter(
                detection_path(detection_dir, camera.camera_id),
                camera.name,
                camera.detection_quality,
                camera.detection_max_width,
                camera.head_blur,
            )
        )
        self._last_save: datetime | None = None
        self._last_counts: dict[str, int | None] = {}
        self.last_ts: datetime | None = None
        self.frames = 0
        # Training pictures (D48): set by the service when a collection may be open.
        self.collector: Collector | None = None
        self.warming = False  # catch-up: only fill the counts, this time was already checked
        self.still: Callable[[datetime], Frame | None] | None = None  # catch-up: a saved picture near a time

    @property
    def zones(self) -> list[ZoneDef]:
        return list(self._zones)

    @property
    def detector(self) -> Detector:
        return self._detector

    @property
    def rules(self) -> tuple[RuleDef, ...]:
        return self._engine.rules

    def wants_things(self) -> bool:
        """True when a rule of this camera watches vehicles or animals."""
        return any(r.enabled and r.measure in THING_MEASURES for r in self.rules)

    def rule_state(self) -> list[dict[str, Any]]:
        """Catch-up (D53): what the rules remember now, saved with the progress."""
        return self._engine.dump_state()

    def carry_on(self, state: Iterable[dict[str, Any]]) -> set[tuple[str, str]]:
        """Catch-up (D53): go on from a saved rule state. Returns the alerts still going on."""
        self._open = {_key(*key) for key in self._engine.load_state(state)}
        return set(self._open)

    def replace_rules(self, rules: Sequence[RuleDef]) -> None:
        self._engine.replace_rules(narrow_rules(rules, self._cam_id, {z.zone_id for z in self._zones}))
        self._kit = kit_wants(self.rules)
        self._still.set_rules(self.rules)

    def set_open_permits(self, zone_ids: Iterable[str]) -> None:
        """Zones with an open permit to work (D43), from the config poll."""
        self._engine.set_open_permits(zone_ids)

    def set_timezone(self, name: str) -> None:
        if name != self._timezone:
            self._timezone = name
            self._engine.set_timezone(site_zone(name))

    def replace_still(self, config: StillConfig) -> None:
        """New "not moving" settings for this camera without a restart. Only rebuilt when they changed."""
        if config == self.camera.still:
            return
        self.camera = replace(self.camera, still=config)
        self._still.set_base(config)

    def replace_blocked(self, config: BlockedConfig) -> None:
        """New blocked camera settings, or a person said this is the new normal view (D70)."""
        self.camera = replace(self.camera, blocked=config)
        if self._blocked.replace_config(config):
            self._health.forget_reference()

    def replace_people(self, limits: PersonLimits) -> None:
        """New "how sure" and "smallest person" values for this camera without a restart."""
        self.camera = replace(self.camera, people=limits)
        self._people.limits = limits

    def replace_track(self, config: TrackConfig) -> None:
        """New `track.*` values without a restart. People in view are followed afresh."""
        if config == self.camera.track:
            return
        self.camera = replace(self.camera, track=config)
        self._tracker = ByteTrackTracker.for_camera(config, self.camera.checks_per_second)
        self._pipeline.replace_tracker(self._tracker)

    def replace_head_blur(self, blur: bool) -> None:
        """Head blur switched on or off (D60). Strip frames already held keep what they had."""
        self.camera = replace(self.camera, head_blur=blur)
        self._people.blur = blur
        if self._detection is not None:
            self._detection.blur = blur

    def replace_strip(self, config: StripConfig) -> None:
        """New picture strip settings (A-11). Frames held for the old ones are dropped."""
        self.camera = replace(self.camera, strip=config)
        self._strip.set_config(config)

    def replace_setup(
        self,
        zones: Sequence[ZoneDef],
        zone_smoothing: dict[str, float],
        rules: Sequence[RuleDef],
        zone_hold: dict[str, float] | None = None,
    ) -> None:
        """A newly published version: new zones and rules without a restart (blueprint 4.4).

        Rules are checked first; if they fail, nothing changes. A zone with the same shape keeps
        its counts, so a limit change does not flash Can't see.
        """
        zones, ignore = split_ignored(zones)
        self._engine.replace_rules(narrow_rules(rules, self._cam_id, {z.zone_id for z in zones}))
        old = {c.zone.zone_id: c for c in self._counters}
        counters: list[ZoneCounter] = []
        for zone in zones:
            kept = old.get(zone.zone_id)
            window = zone_smoothing[zone.zone_id]
            hold = (zone_hold or {}).get(zone.zone_id, 0.0)
            reuse = kept is not None and kept.retarget(zone, window, hold)
            counters.append(kept if reuse and kept is not None else ZoneCounter(zone, window, hold))
        self._zones, self._smoothing, self._counters = list(zones), zone_smoothing, counters
        self._ignore = ignore
        self._owned = [z for z in zones if z.camera_ids[0] == self._cam_id]
        self._kit = kit_wants(self.rules)
        self._still.set_rules(self.rules)
        self._things.set_zones(self._owned, zone_smoothing)
        self._pipeline.replace_counters(counters, ignore)

    async def run(self, source: VideoSource) -> None:
        """Play the source to its end. The pipeline runs in a thread so other cameras keep going."""
        await self.start()
        self._pipeline = Pipeline(
            source,
            self._health,
            self._detector,
            self._tracker,
            self._counters,
            self._ignore,
            self.wants_things,
            self._blocked,
        )
        results = self._pipeline.run()
        try:
            while (res := await asyncio.to_thread(next, results, None)) is not None:
                await self._handle(res)
        finally:
            results.close()
            await self.finish()

    async def start(self) -> None:
        self._open |= await self._store.open_incidents()

    async def process(self, frame: Frame) -> None:
        """Live: one frame. The check runs in a thread so other cameras keep going."""
        await self._handle(await asyncio.to_thread(self._pipeline.step, frame))

    async def tick(self, now: datetime) -> None:
        """Live: no frame arrived. The camera goes Unknown, its zones Unknown; the watermark stays put."""
        health, counts = self._pipeline.stalled(now)
        await self._apply(now, health, counts, None)

    async def quiet(self, ts: datetime, reason: HealthReason | None) -> None:
        """Catch-up (D53): the scout saw nobody around ts, or could not see for `reason`."""
        health, counts = self._pipeline.quiet(ts, reason)
        if health.healthy:
            self._still.observe(ts, [], 1, 1)
            self._things.observe(ts, [], [])
        await self._apply(ts, health, counts, None)

    async def blind(self, ts: datetime) -> None:
        """Catch-up (D53): no saved video from ts on. Unknown, never Empty."""
        await self.quiet(ts, HealthReason.SYSTEM_OFF)

    async def finish(self) -> None:
        if self.last_ts is not None:
            await self._store.watermark(self.camera.camera_id, self.last_ts)

    async def _handle(self, res: FrameResult) -> None:
        self.last_ts = res.frame.meta.ts
        self.frames += 1
        self._show(res)
        if res.health.healthy:
            self._things.observe(res.frame.meta.ts, [t.box for t in res.tracks], res.things)
        if self.collector is not None:
            meta = res.frame.meta
            self.collector.observe(self.camera.camera_id, meta.ts, res.frame.image, res.tracks, self._zones)
        await self._apply(res.frame.meta.ts, res.health, res.counts, res)

    def _show(self, res: FrameResult) -> None:
        """Detection view: hand the checked frame to the thread pool unless the last write still runs."""
        if self._detection is not None:
            kit = {} if self._ppe is None else self._ppe.labels(res.frame.meta.ts)
            self._detection.submit(
                res.frame.image, res.tracks, self._zones, res.counts, datetime.now(), kit, res.heads
            )

    async def _apply(
        self, ts: datetime, health: CameraHealth, counts: list[ZoneCount], res: FrameResult | None
    ) -> None:
        self._clock.set(ts)
        zone_counts = {c.zone_id: c for c in counts}
        still, rule_still = self._still_counts(health, res)
        if not health.healthy:
            self._things.reset()
        if self.warming:
            return
        inp = MeasureInput(
            ts=ts,
            zone_counts=zone_counts,
            camera_health={self._cam_id: health},
            fresh_counts={c.zone.zone_id: c.fresh(ts) for c in self._counters},
            still_counts=still,
            rule_still_counts=rule_still,
            kit_counts=self._kit_counts(ts, health, res),
            thing_counts=self._things.counts(ts),
        )
        await self._record(ts, health, zone_counts, res)
        for firing in self._engine.evaluate(inp):
            await self._fire(firing, res, zone_counts, health)
        for end in self._engine.take_ends():
            await self._store.condition_end(*_key(end.rule_id, end.subject_id), end.ended_at, end.reason)
        if res is not None and health.healthy:
            boxes = _to_blur(res)
            self._strip.observe(self._engine.waiting(), ts, res.frame.image, boxes, self.camera.head_blur)
        for rule_id, subject in self._engine.cleared(inp):
            key = _key(rule_id, subject)
            if key in self._open:
                self._open.discard(key)
                await self._store.resolve_open(key[0], key[1], ts)

    def _still_counts(
        self, health: CameraHealth, res: FrameResult | None
    ) -> tuple[StillCounts, dict[str, StillCounts]]:
        """People not moving per zone, and per rule with its own values (D46). Only numbers leave (D34)."""
        if not health.healthy:
            self._still.reset()
        elif res is not None:
            meta = res.frame.meta
            self._still.observe(meta.ts, res.tracks, meta.width, meta.height)
        return self._still.counts(self._zones)

    def _kit_counts(self, ts: datetime, health: CameraHealth, res: FrameResult | None) -> KitCounts:
        """Safety kit (D38): start a check when due; per watched zone and item, people missing it."""
        if self._ppe is None:
            return {}
        if not health.healthy:
            self._ppe.reset()
        elif res is not None:
            self._ppe.observe(ts, res.frame.image, res.tracks, self._zones, frozenset(self._kit))
        return self._ppe.counts(ts, self._kit)

    async def _record(
        self,
        ts: datetime,
        health: CameraHealth,
        zone_counts: dict[str, ZoneCount],
        res: FrameResult | None,
    ) -> None:
        frame = res is not None
        reason = health.reason.value if health.reason else None
        await self._store.camera_health(self.camera.camera_id, ts, health.healthy, reason)
        save = self._last_save is None or (ts - self._last_save).total_seconds() >= SAVE_EVERY_SECONDS
        for zone in self._owned:
            zc = zone_counts.get(zone.zone_id)
            if zc is None:  # a check started before a new version arrived; the next one has it
                continue
            key = uuid.UUID(zone.zone_id)
            await self._store.zone_state(key, ts, zc.state.value)
            changed = self._last_counts.get(zone.zone_id, -1) != zc.count
            self._last_counts[zone.zone_id] = zc.count
            if save or changed:  # a change is saved at once, so screens show the count as it moves
                await self._store.zone_sample(key, ts, zc.count, zc.state.value)
        if save:
            self._last_save = ts
            if res is not None:
                feet = [(t.box.foot.x, t.box.foot.y) for t in res.tracks]
                await self._store.foot_points(self.camera.camera_id, ts, feet, self.camera.feet_kept)
            if frame:  # the watermark is the last frame seen, never the time of a stall
                await self._store.watermark(self.camera.camera_id, ts)

    async def _fire(
        self, firing: Firing, res: FrameResult | None, zone_counts: dict[str, ZoneCount], health: CameraHealth
    ) -> None:
        if firing.repeat:  # inside the quiet time or over the cap: counted, no new incident (D45)
            await self._store.add_repeat(firing.rule_id, firing.subject_id, firing.fired_at)
            return
        reason = health.reason.value if health.reason else "healthy"
        explanation = explanation_payload(
            firing,
            model_name=self.camera.model,
            smoothing_seconds=self._smoothing.get(firing.subject_id, 0.0),
            checks_per_second=self.camera.checks_per_second,
            zone_count=zone_counts.get(firing.subject_id),
            camera_health={self._cam_id: reason},
            covered_percent=health.covered_percent,
        )
        row = incident_row(firing, self._site, self.camera.model, explanation)
        if res is not None:
            image, boxes = res.frame.image, _to_blur(res)
            if not res.health.healthy and self.camera.head_blur:
                # A camera that cannot see counts nobody, but its picture can still show people.
                boxes = (await asyncio.to_thread(look, self.detector, image)).heads
            snapshot = await self._save_snapshot(row["id"], firing, image, boxes)
        else:
            snapshot = await self._save_still(row["id"], firing)
        strip = await save_strip(
            self._media, self._media_base(row["id"], firing), self._strip_frames(firing, res)
        )
        incident_id = await self._store.create_incident(row, snapshot, strip)
        if incident_id is None:
            for rel in [snapshot, *(p.path for p in strip)]:
                if rel is not None:
                    (self._media / rel).unlink(missing_ok=True)
            return
        self._open.add(_key(firing.rule_id, firing.subject_id))
        log.info("incident %s opened for rule %s", incident_id, firing.rule_id)

    def _media_base(self, incident_id: uuid.UUID, firing: Firing) -> str:
        return f"{self._site}/{firing.fired_at.date().isoformat()}/{incident_id}"

    def _strip_frames(self, firing: Firing, res: FrameResult | None) -> list[StripFrame]:
        """The frames kept over the waiting time, then the alert frame. Only from a camera that sees."""
        alert = None
        if res is not None and res.health.healthy:
            boxes = _to_blur(res)
            alert = self._strip.alert_frame(firing.fired_at, res.frame.image, boxes, self.camera.head_blur)
        return self._strip.take(firing.rule_id, firing.subject_id, firing.condition_since, alert)

    async def _save_still(self, incident_id: uuid.UUID, firing: Firing) -> str | None:
        """Catch-up (D53): an alert in skimmed time gets the nearest saved picture, blurred like any other."""
        frame = None if self.still is None else await asyncio.to_thread(self.still, firing.fired_at)
        if frame is None:
            return None
        seen = await asyncio.to_thread(look, self.detector, frame.image)
        return await self._save_snapshot(incident_id, firing, frame.image, seen.heads)

    async def _save_snapshot(
        self, incident_id: uuid.UUID, firing: Firing, image: NDArray[np.uint8], boxes: Sequence[Box]
    ) -> str | None:
        if self.camera.head_blur:
            image = blur_heads(image, boxes)
        rel = f"{self._media_base(incident_id, firing)}.jpg"
        try:
            await asyncio.to_thread(save_jpeg, image, self._media / rel)
        except OSError:
            log.exception("snapshot not saved for incident %s", incident_id)
            return None
        return rel
