"""Zone counting, smoothing and state (blueprint 3.2, 3.3)."""

from __future__ import annotations

import statistics
from collections import deque
from collections.abc import Mapping, Sequence
from datetime import datetime, timedelta

from contracts.vision import Box, Point, ZoneCount, ZoneDef, ZoneState
from vision.zones.geometry import in_any, point_in_polygon


def drop_ignored(boxes: Sequence[Box], ignore_areas: Sequence[Sequence[Point]]) -> list[Box]:
    """Remove boxes whose foot point is inside any ignore polygon."""
    return [b for b in boxes if not in_any(b.foot, ignore_areas)]


def raw_count(boxes: Sequence[Box], zone: ZoneDef) -> int:
    """Number of foot points inside the zone polygon."""
    return sum(1 for b in boxes if point_in_polygon(b.foot, zone.polygon))


class MedianSmoother:
    """Median of the counts seen in the last `window_seconds`.

    Uses `median_low` so the result is always a whole number that was actually observed, and is
    deterministic on an even number of samples (no 0.5 people, no rounding choice).
    """

    def __init__(self, window_seconds: float) -> None:
        if window_seconds <= 0:
            raise ValueError("window_seconds must be positive")
        self._window = timedelta(seconds=window_seconds)
        self._samples: deque[tuple[datetime, int]] = deque()

    def add(self, ts: datetime, count: int) -> None:
        self._samples.append((ts, count))

    def clear(self) -> None:
        self._samples.clear()

    def value(self, now: datetime) -> int | None:
        """Median of samples in (now - window, now]; None when none (unknown, never 0)."""
        start = now - self._window
        while self._samples and self._samples[0][0] <= start:
            self._samples.popleft()
        counts = [c for t, c in self._samples if t <= now]
        if not counts:
            return None
        return statistics.median_low(counts)


def combine_cameras(per_camera: Mapping[str, int | None]) -> tuple[int | None, bool]:
    """Highest known count (never the sum, cameras overlap) and whether some cameras are unknown."""
    known = [c for c in per_camera.values() if c is not None]
    if not known:
        return None, False
    return max(known), len(known) < len(per_camera)


def zone_state(count: int | None, zone: ZoneDef) -> ZoneState:
    if count is None:
        return ZoneState.UNKNOWN
    if zone.max_people is not None and count > zone.max_people:
        return ZoneState.OVER_LIMIT
    if zone.min_people > 0 and count == 0:
        return ZoneState.EMPTY
    if count < zone.min_people:
        return ZoneState.SHORT
    return ZoneState.COVERED


class ZoneCounter:
    def __init__(self, zone: ZoneDef, window_seconds: float) -> None:
        self._zone = zone
        self._smoothers = {cam: MedianSmoother(window_seconds) for cam in zone.camera_ids}

    def observe(self, camera_id: str, ts: datetime, boxes: Sequence[Box] | None) -> None:
        """`boxes=None` means the camera is unhealthy at ts: it contributes unknown."""
        smoother = self._smoothers[camera_id]
        if boxes is None:
            smoother.clear()
        else:
            smoother.add(ts, raw_count(boxes, self._zone))

    def snapshot(self, now: datetime) -> ZoneCount:
        per_camera = {cam: s.value(now) for cam, s in self._smoothers.items()}
        count, partly = combine_cameras(per_camera)
        return ZoneCount(
            zone_id=self._zone.zone_id,
            ts=now,
            count=count,
            state=zone_state(count, self._zone),
            partly_seen=partly,
        )
