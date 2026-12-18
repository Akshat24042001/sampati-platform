"""Timestamp based frame sampler. Pure: no I/O, no clock."""

from __future__ import annotations

from datetime import datetime


class RateSampler:
    """Keep the first frame, then a frame once at least 1/rate seconds passed since the last kept."""

    def __init__(self, rate_per_second: float) -> None:
        if not rate_per_second > 0:
            raise ValueError("rate_per_second must be greater than 0")
        self._interval = 1.0 / rate_per_second
        self._last: datetime | None = None

    def keep(self, ts: datetime) -> bool:
        if self._last is not None:
            elapsed = (ts - self._last).total_seconds()
            # Small tolerance so 25 fps timestamps (0.04 steps) land on exact 5 per second.
            if elapsed < self._interval - 1e-6:
                return False
        self._last = ts
        return True
