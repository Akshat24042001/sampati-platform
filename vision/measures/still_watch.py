"""Who in a camera view has barely moved lately, kept as a zone count only (D34, D37).

Per track, only recent foot positions are held in memory, for at most one window. Nothing is
written, there is no identity, and a track is forgotten once it has been gone longer than the
tracker keeps lost people. The only output is how many still people stand in each zone.

A track is still when it has been seen for a whole window and every foot point in that window lies
within `move_limit` (a part of the picture height) of the window's middle point. The middle point is
the median, so one jittery box does not move it. A new or switched track id starts with no history,
so an id switch can hide a still person for one window but never adds one.
"""

from __future__ import annotations

import math
import statistics
from collections import deque
from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import datetime, timedelta

from contracts.vision import DEFAULT_BODY_OVERLAP, Box, Point, Track
from vision.zones.geometry import person_in_polygon, point_in_polygon


@dataclass
class _History:
    born: datetime
    last_seen: datetime
    box: Box | None = None
    points: deque[tuple[datetime, float, float]] = field(default_factory=deque)


@dataclass(frozen=True)
class StillConfig:
    window_seconds: float
    move_limit: float
    keep_lost_seconds: float


class StillWatcher:
    def __init__(self, config: StillConfig) -> None:
        if config.window_seconds <= 0 or config.move_limit <= 0:
            raise ValueError("window_seconds and move_limit must be positive")
        self._window = timedelta(seconds=config.window_seconds)
        self._limit = config.move_limit
        self._keep_lost = timedelta(seconds=max(0.0, config.keep_lost_seconds))
        self._tracks: dict[int, _History] = {}
        self._seeing_since: datetime | None = None
        self._now: datetime | None = None
        self._aspect = 1.0

    def reset(self) -> None:
        """The camera cannot see: forget everything and warm up again."""
        self._tracks.clear()
        self._seeing_since = None
        self._now = None

    def observe(self, ts: datetime, tracks: Sequence[Track] | None, width: int, height: int) -> None:
        """`tracks=None` means the camera is unhealthy at ts."""
        if tracks is None:
            self.reset()
            return
        if self._seeing_since is None:
            self._seeing_since = ts
        self._now = ts
        self._aspect = width / height
        start = ts - self._window
        for track in tracks:
            foot = track.box.foot
            hist = self._tracks.get(track.track_id)
            if hist is None or ts - hist.last_seen > self._keep_lost:
                hist = _History(born=ts, last_seen=ts)
                self._tracks[track.track_id] = hist
            hist.last_seen = ts
            hist.box = track.box
            hist.points.append((ts, foot.x, foot.y))
            while hist.points and hist.points[0][0] < start:
                hist.points.popleft()
        gone = [tid for tid, h in self._tracks.items() if ts - h.last_seen > self._keep_lost]
        for tid in gone:
            del self._tracks[tid]

    def _still_point(self, hist: _History) -> Point | None:
        if self._now is None or hist.last_seen != self._now or self._now - hist.born < self._window:
            return None
        mx = statistics.median(p[1] for p in hist.points)
        my = statistics.median(p[2] for p in hist.points)
        for _, x, y in hist.points:
            if math.hypot((x - mx) * self._aspect, y - my) > self._limit:
                return None
        return Point(x=mx, y=my)

    def count_in(
        self, polygon: Sequence[Point], count_by: str = "feet", overlap: float = DEFAULT_BODY_OVERLAP
    ) -> int | None:
        """Still people inside the polygon now; None while warming up or unable to see.

        Feet mode uses the steady foot point; body mode uses the person's latest box (same rule as counting).
        """
        if self._now is None or self._seeing_since is None or self._now - self._seeing_since < self._window:
            return None
        total = 0
        for hist in self._tracks.values():
            point = self._still_point(hist)
            if point is None or hist.box is None:
                continue
            if count_by == "body":
                total += person_in_polygon(hist.box, polygon, "body", overlap)
            else:  # the steady point, not the latest jittery box
                total += point_in_polygon(point, polygon)
        return total
