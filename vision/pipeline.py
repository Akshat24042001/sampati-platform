"""Frame-by-frame pipeline: health, detect, track, zone counts (blueprint 3.2).

Time comes only from frame timestamps, so a clip and a live camera behave the same way.
"""

from __future__ import annotations

import logging
from collections.abc import Generator, Sequence
from dataclasses import dataclass

from contracts.vision import CameraHealth, Track, ZoneCount
from vision.detect.base import Detector
from vision.health.checker import HealthChecker
from vision.sources.base import Frame, VideoSource
from vision.track.base import Tracker
from vision.zones.counter import ZoneCounter

log = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True)
class FrameResult:
    """Everything known about one frame. `tracks` is empty when the camera is not healthy."""

    frame: Frame
    health: CameraHealth
    tracks: list[Track]
    counts: list[ZoneCount]


class Pipeline:
    def __init__(
        self,
        source: VideoSource,
        health: HealthChecker,
        detector: Detector,
        tracker: Tracker,
        zone_counters: Sequence[ZoneCounter],
    ) -> None:
        self._source = source
        self._health = health
        self._detector = detector
        self._tracker = tracker
        self._counters = list(zone_counters)

    def _step(self, frame: Frame) -> FrameResult:
        meta = frame.meta
        health = self._health.observe(frame)
        tracks: list[Track] = []
        if health.healthy:
            detections = self._detector.detect(frame.image)
            tracks = self._tracker.update(detections, meta.width, meta.height)
            boxes = [t.box for t in tracks]
            for counter in self._counters:
                counter.observe(meta.camera_id, meta.ts, boxes)
        else:
            # Unknown, never zero: the zone counters drop their samples for this camera.
            self._tracker.reset()
            for counter in self._counters:
                counter.observe(meta.camera_id, meta.ts, None)
        counts = [counter.snapshot(meta.ts) for counter in self._counters]
        return FrameResult(frame=frame, health=health, tracks=tracks, counts=counts)

    def run(self) -> Generator[FrameResult]:
        """Open the source, yield one result per frame until it ends, then close it."""
        self._source.open()
        try:
            while (frame := self._source.read()) is not None:
                yield self._step(frame)
        finally:
            self._source.close()
