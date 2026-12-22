"""Rule time windows (D42). Pure: a window and a local time in, on or off out."""

from __future__ import annotations

from datetime import datetime

from contracts.rules import DAYS_IN_WEEK, RuleWindow

MINUTES_PER_HOUR = 60


def _minutes(clock: str) -> int:
    hours, minutes = clock.split(":")
    return int(hours) * MINUTES_PER_HOUR + int(minutes)


def in_window(window: RuleWindow | None, local_dt: datetime) -> bool:
    """True when `local_dt` (already in the site time zone) is inside the window. None is always.

    An end at or before the start crosses midnight: the part after midnight belongs to the day
    before, so a Monday 22:00 to 06:00 window is on until Tuesday 06:00.
    """
    if window is None:
        return True
    day = local_dt.weekday()
    now = local_dt.hour * MINUTES_PER_HOUR + local_dt.minute
    start, end = _minutes(window.start), _minutes(window.end)
    if start < end:
        return day in window.days and start <= now < end
    yesterday = (day - 1) % DAYS_IN_WEEK
    return (day in window.days and now >= start) or (yesterday in window.days and now < end)
