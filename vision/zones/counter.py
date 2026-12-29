"""Zone counting, smoothing and state (blueprint 3.2, 3.3)."""

from __future__ import annotations

import statistics
from collections import deque
from collections.abc import Mapping, Sequence
from datetime import datetime, timedelta

from contracts.vision import IGNORE_KIND, Box, Point, Track, ZoneCount, ZoneDef, ZoneState
from vision.zones.geometry import in_any, person_in_zone

# Alerts about people who are there look back this far: two of three checks at 2 a second must agree.
FRESH_SECONDS = 1.5


def drop_ignored(boxes: Sequence[Box], ignore_areas: Sequence[Sequence[Point]]) -> list[Box]:
    """Remove boxes whose foot point is inside any ignore polygon."""
    return [b for b in boxes if not in_any(b.foot, ignore_areas)]


def split_ignored(zones: Sequence[ZoneDef]) -> tuple[list[ZoneDef], list[ZoneDef]]:
    """(zones to count, Ignore areas). Ignore areas are never counted or shown as zones (D47, D51)."""
    return [z for z in zones if z.kind != IGNORE_KIND], [z for z in zones if z.kind == IGNORE_KIND]


def drop_ignored_tracks(tracks: Sequence[Track], ignore: Sequence[ZoneDef]) -> list[Track]:
    """Remove people inside an Ignore area, by that area's own counting (feet or body share)."""
    if not ignore:
        return list(tracks)
    return [t for t in tracks if not any(person_in_zone(t.box, area) for area in ignore)]


def raw_count(boxes: Sequence[Box], zone: ZoneDef) -> int:
    """People inside the zone: feet point (default) or enough of the body box (zone.count_by)."""
    return sum(1 for b in boxes if person_in_zone(b, zone))


class MedianSmoother:
    """Median of the counts seen in the last `window_seconds`.

    Uses `median_low` so the result is always a whole number that was actually observed, and is
    deterministic on an even number of samples (no 0.5 people, no rounding choice).

    No value until the samples cover a whole window without a gap: right after a start, a reconnect
    or a pause the tracker has not confirmed people yet, so an early 0 would be a false Empty.
    """

    def __init__(self, window_seconds: float) -> None:
        if window_seconds <= 0:
            raise ValueError("window_seconds must be positive")
        self._window = timedelta(seconds=window_seconds)
        self._samples: deque[tuple[datetime, int]] = deque()
        self._covered_from: datetime | None = None

    def add(self, ts: datetime, count: int) -> None:
        self._drop_before(ts - self._window)
        if not self._samples:
            self._covered_from = ts
        self._samples.append((ts, count))

    def clear(self) -> None:
        self._samples.clear()
        self._covered_from = None

    def _drop_before(self, start: datetime) -> None:
        while self._samples and self._samples[0][0] <= start:
            self._samples.popleft()

    def value(self, now: datetime) -> int | None:
        """Median of samples in (now - window, now]; None when none (unknown, never 0)."""
        self._drop_before(now - self._window)
        counts = [c for t, c in self._samples if t <= now]
        if not counts or self._covered_from is None or now - self._covered_from < self._window:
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
    def __init__(self, zone: ZoneDef, window_seconds: float, hold_seconds: float = 0.0) -> None:
        self._zone = zone
        self._window = window_seconds
        self._hold = timedelta(seconds=hold_seconds)
        self._smoothers = {cam: MedianSmoother(window_seconds) for cam in zone.camera_ids}
        fresh = min(window_seconds, FRESH_SECONDS)
        self._fresh = {cam: MedianSmoother(fresh) for cam in zone.camera_ids}
        # Held result: a known state must last `hold_seconds` before it replaces another known state.
        self._held: tuple[int | None, ZoneState] | None = None
        self._pending: tuple[ZoneState, datetime] | None = None

    @property
    def zone(self) -> ZoneDef:
        return self._zone

    def retarget(self, zone: ZoneDef, window_seconds: float, hold_seconds: float | None = None) -> bool:
        """Take new limits or a new name and keep the counts, when the shape and cameras are the same."""
        same = (
            zone.zone_id == self._zone.zone_id
            and zone.polygon == self._zone.polygon
            and zone.camera_ids == self._zone.camera_ids
            and window_seconds == self._window
        )
        if same:
            self._zone = zone
            if hold_seconds is not None:
                self._hold = timedelta(seconds=hold_seconds)
        return same

    def observe(self, camera_id: str, ts: datetime, boxes: Sequence[Box] | None) -> None:
        """`boxes=None` means the camera is unhealthy at ts: it contributes unknown."""
        smoothers = (self._smoothers[camera_id], self._fresh[camera_id])
        if boxes is None:
            for smoother in smoothers:
                smoother.clear()
            return
        count = raw_count(boxes, self._zone)
        for smoother in smoothers:
            smoother.add(ts, count)

    def fresh(self, now: datetime) -> int | None:
        """The newest count, for alerts about people who are there: a short middle value and no hold."""
        return combine_cameras({cam: s.value(now) for cam, s in self._fresh.items()})[0]

    def snapshot(self, now: datetime) -> ZoneCount:
        per_camera = {cam: s.value(now) for cam, s in self._smoothers.items()}
        count, partly = combine_cameras(per_camera)
        count, state = self._steady(count, zone_state(count, self._zone), now)
        return ZoneCount(zone_id=self._zone.zone_id, ts=now, count=count, state=state, partly_seen=partly)

    def _steady(self, count: int | None, state: ZoneState, now: datetime) -> tuple[int | None, ZoneState]:
        """Hold a known state until a different known state has lasted the hold time.

        Unknown always shows at once (Can't see is never hidden), and the first known state after
        Unknown shows at once too (the smoother already waited a full window).
        """
        held = self._held
        if state is ZoneState.UNKNOWN or held is None or held[1] is ZoneState.UNKNOWN or state is held[1]:
            self._held, self._pending = (count, state), None
            return count, state
        if self._pending is None or self._pending[0] is not state:
            self._pending = (state, now)
        if now - self._pending[1] >= self._hold:
            self._held, self._pending = (count, state), None
            return count, state
        return held
