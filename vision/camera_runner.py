"""One camera: source to pipeline to rules to the store (blueprint 3.2, 8; D26)."""

from __future__ import annotations

import asyncio
import logging
import uuid
from collections.abc import Sequence
from datetime import datetime
from pathlib import Path

from contracts.rules import Firing, RuleDef
from contracts.vision import VISION_HEARTBEAT_SECONDS, ZoneCount, ZoneDef
from vision.blur import blur_heads, save_jpeg
from vision.clock import FakeClock
from vision.detect.base import Detector
from vision.health.checker import HealthChecker
from vision.measures import MeasureInput
from vision.pipeline import FrameResult, Pipeline
from vision.rules.engine import RuleEngine
from vision.setup_reader import CameraSetup
from vision.sources.base import VideoSource
from vision.store import Store, explanation_payload, incident_row
from vision.track.bytetrack import ByteTrackTracker
from vision.zones.counter import ZoneCounter

log = logging.getLogger(__name__)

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
        store: Store,
        media_dir: Path,
        detector: Detector,
    ) -> None:
        self.camera = camera
        self._cam_id = str(camera.camera_id)
        self._site = site_id
        self._store = store
        self._media = media_dir
        self._detector = detector
        self._zones = list(zones)
        self._smoothing = zone_smoothing
        self._clock = FakeClock(camera.created_at)
        self._engine = RuleEngine(narrow_rules(rules, self._cam_id, {z.zone_id for z in zones}), self._clock)
        self._health = HealthChecker(self._cam_id)
        self._tracker = ByteTrackTracker()
        self._counters = [ZoneCounter(z, zone_smoothing[z.zone_id]) for z in zones]
        self._owned = [z for z in zones if z.camera_ids[0] == self._cam_id]
        self._open: set[tuple[str, str]] = set()
        self._last_save: datetime | None = None
        self.last_ts: datetime | None = None
        self.frames = 0

    def replace_rules(self, rules: Sequence[RuleDef]) -> None:
        self._engine.replace_rules(narrow_rules(rules, self._cam_id, {z.zone_id for z in self._zones}))

    async def run(self, source: VideoSource) -> None:
        """Play the source to its end. The pipeline runs in a thread so other cameras keep going."""
        self._open |= await self._store.open_incidents()
        pipeline = Pipeline(source, self._health, self._detector, self._tracker, self._counters)
        results = pipeline.run()
        try:
            while (res := await asyncio.to_thread(next, results, None)) is not None:
                await self._handle(res)
        finally:
            results.close()
            if self.last_ts is not None:
                await self._store.watermark(self.camera.camera_id, self.last_ts)

    async def _handle(self, res: FrameResult) -> None:
        ts = res.frame.meta.ts
        self._clock.set(ts)
        self.last_ts = ts
        self.frames += 1
        zone_counts = {c.zone_id: c for c in res.counts}
        inp = MeasureInput(ts=ts, zone_counts=zone_counts, camera_health={self._cam_id: res.health})
        await self._record(res, zone_counts)
        for firing in self._engine.evaluate(inp):
            await self._fire(firing, res, zone_counts)
        for rule_id, subject in self._engine.cleared(inp):
            key = _key(rule_id, subject)
            if key in self._open:
                self._open.discard(key)
                await self._store.resolve_open(key[0], key[1], ts)

    async def _record(self, res: FrameResult, zone_counts: dict[str, ZoneCount]) -> None:
        ts, health = res.frame.meta.ts, res.health
        reason = health.reason.value if health.reason else None
        await self._store.camera_health(self.camera.camera_id, ts, health.healthy, reason)
        save = self._last_save is None or (ts - self._last_save).total_seconds() >= SAVE_EVERY_SECONDS
        for zone in self._owned:
            zc = zone_counts[zone.zone_id]
            key = uuid.UUID(zone.zone_id)
            await self._store.zone_state(key, ts, zc.state.value)
            if save:
                await self._store.zone_sample(key, ts, zc.count, zc.state.value)
        if save:
            self._last_save = ts
            await self._store.watermark(self.camera.camera_id, ts)

    async def _fire(self, firing: Firing, res: FrameResult, zone_counts: dict[str, ZoneCount]) -> None:
        reason = res.health.reason.value if res.health.reason else "healthy"
        explanation = explanation_payload(
            firing,
            model_name=self.camera.model,
            smoothing_seconds=self._smoothing.get(firing.subject_id, 0.0),
            checks_per_second=self.camera.checks_per_second,
            zone_count=zone_counts.get(firing.subject_id),
            camera_health={self._cam_id: reason},
        )
        row = incident_row(firing, self._site, self.camera.model, explanation)
        snapshot = await self._save_snapshot(row["id"], firing, res)
        incident_id = await self._store.create_incident(row, snapshot)
        if incident_id is None:
            if snapshot is not None:
                (self._media / snapshot).unlink(missing_ok=True)
            return
        self._open.add(_key(firing.rule_id, firing.subject_id))
        log.info("incident %s opened for rule %s", incident_id, firing.rule_id)

    async def _save_snapshot(self, incident_id: uuid.UUID, firing: Firing, res: FrameResult) -> str | None:
        image = res.frame.image
        if self.camera.head_blur:
            image = blur_heads(image, [t.box for t in res.tracks])
        rel = f"{self._site}/{firing.fired_at.date().isoformat()}/{incident_id}.jpg"
        try:
            await asyncio.to_thread(save_jpeg, image, self._media / rel)
        except OSError:
            log.exception("snapshot not saved for incident %s", incident_id)
            return None
        return rel
