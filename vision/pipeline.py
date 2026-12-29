"""Frame-by-frame pipeline: health, detect, track, zone counts (blueprint 3.2).

Time comes only from frame timestamps, so a clip and a live camera behave the same way.
"""

from __future__ import annotations

import logging
from collections.abc import Callable, Generator, Sequence
from dataclasses import dataclass, field
from datetime import datetime

from contracts.vision import Box, CameraHealth, Detection, HealthReason, Thing, Track, ZoneCount, ZoneDef
from vision.detect.base import Detector
from vision.detect.person_filter import look
from vision.health.blocked import BlockedWatch
from vision.health.checker import HealthChecker
from vision.sources.base import Frame, VideoSource
from vision.track.base import Tracker
from vision.zones.counter import ZoneCounter, drop_ignored_tracks
from vision.zones.geometry import person_in_zone

log = logging.getLogger(__name__)

# What a blocker can look like to the other checks. No picture, or no light, is said as it is.
MISTAKEN = (None, HealthReason.FROZEN, HealthReason.BLURRED, HealthReason.MOVED)


@dataclass(frozen=True, slots=True)
class FrameResult:
    """Everything known about one frame. `tracks` is empty when the camera is not healthy."""

    frame: Frame
    health: CameraHealth
    tracks: list[Track]
    counts: list[ZoneCount]
    things: list[Thing] = field(default_factory=list)  # vehicles and animals, only when a rule asks
    heads: list[Box] = field(default_factory=list)  # to blur, counted or not (D59)


class Pipeline:
    def __init__(
        self,
        source: VideoSource | None,
        health: HealthChecker,
        detector: Detector,
        tracker: Tracker,
        zone_counters: Sequence[ZoneCounter],
        ignore: Sequence[ZoneDef] = (),
        wants_things: Callable[[], bool] = lambda: False,
        blocked: BlockedWatch | None = None,
    ) -> None:
        self._blocked = blocked
        self._wants_things = wants_things
        self._source = source
        self._health = health
        self._detector = detector
        self._tracker = tracker
        self._counters = list(zone_counters)
        self._ignore = list(ignore)

    def replace_counters(self, zone_counters: Sequence[ZoneCounter], ignore: Sequence[ZoneDef] = ()) -> None:
        """New zones from a newly published version. One list swap, so a running step sees old or new."""
        self._counters, self._ignore = list(zone_counters), list(ignore)

    def replace_tracker(self, tracker: Tracker) -> None:
        """New following settings for this camera."""
        self._tracker = tracker

    def _with_blocked(self, health: CameraHealth) -> CameraHealth:
        """Names a blocker instead of the odd things it looks like (frozen, blurred, turned)."""
        watch = self._blocked
        if watch is None or not watch.blocked or health.reason not in MISTAKEN:
            return health
        if watch.turned:
            return health.model_copy(update={"reason": HealthReason.MOVED})
        return health.model_copy(update={"reason": HealthReason.BLOCKED, "covered_percent": watch.percent})

    def _hidden(self, counter: ZoneCounter) -> bool:
        return self._blocked is not None and (
            self._blocked.turned or self._blocked.hides(counter.zone.polygon)
        )

    def step(self, frame: Frame) -> FrameResult:
        meta = frame.meta
        counters = self._counters
        health = self._health.observe(frame)
        tracks: list[Track] = []
        things: list[Thing] = []
        heads: list[Box] = []
        if health.healthy:
            seen = look(self._detector, frame.image, self._wants_things())
            detections, heads = seen.people, seen.heads
            things = [t for t in seen.things if not any(person_in_zone(t.box, a) for a in self._ignore)]
            # People in an Ignore area are dropped before anything counts, watches or stores them (D47).
            tracks = drop_ignored_tracks(
                self._tracker.update(detections, meta.width, meta.height), self._ignore
            )
            boxes = [t.box for t in tracks]
            self._watch(frame, seen.people, learn=True)
            for counter in counters:
                counter.observe(meta.camera_id, meta.ts, None if self._hidden(counter) else boxes)
        else:
            # Unknown, never zero: the zone counters drop their samples for this camera.
            # The Detection view still shows the picture, so the heads in it are still found.
            unsure = look(self._detector, frame.image)
            heads = unsure.heads
            self._watch(frame, unsure.people, learn=False)
            self._tracker.reset()
            for counter in counters:
                counter.observe(meta.camera_id, meta.ts, None)
        counts = [counter.snapshot(meta.ts) for counter in counters]
        return FrameResult(
            frame=frame,
            health=self._with_blocked(health),
            tracks=tracks,
            counts=counts,
            things=things,
            heads=heads,
        )

    def _watch(self, frame: Frame, people: Sequence[Detection], *, learn: bool) -> None:
        if self._blocked is not None:
            self._blocked.observe(
                frame.image, frame.meta.ts.timestamp(), [d.box for d in people], learn=learn
            )

    def stalled(self, now: datetime) -> tuple[CameraHealth, list[ZoneCount]]:
        """No frame arrived: health from the clock alone, zones Unknown once their samples are old.

        Nothing is counted and nothing is zero: the smoothers only hold old samples, which expire.
        """
        health = self._health.tick(now)
        counters = self._counters
        if not health.healthy:
            self._tracker.reset()
            for counter in counters:
                counter.observe(health.camera_id, now, None)
        return self._with_blocked(health), [counter.snapshot(now) for counter in counters]

    def quiet(self, ts: datetime, reason: HealthReason | None) -> tuple[CameraHealth, list[ZoneCount]]:
        """Catch-up: no frame is given. The scout saw nobody around ts, or could not see (`reason`)."""
        health = self._health.assume(ts, reason)
        self._tracker.reset()
        for counter in self._counters:
            sees = health.healthy and not self._hidden(counter)
            counter.observe(health.camera_id, ts, [] if sees else None)
        return self._with_blocked(health), [counter.snapshot(ts) for counter in self._counters]

    def run(self) -> Generator[FrameResult]:
        """Open the source, yield one result per frame until it ends, then close it."""
        source = self._source
        if source is None:
            raise ValueError("this pipeline has no source; use step() and stalled()")
        source.open()
        try:
            while (frame := source.read()) is not None:
                yield self.step(frame)
        finally:
            source.close()
