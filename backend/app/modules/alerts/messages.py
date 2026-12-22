"""Alert message text (plain, short, Telegram HTML). Pure functions, no database."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from html import escape
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from contracts.rules import Compare

PRIORITY = {"high": "🔴 HIGH", "medium": "🟠 MEDIUM", "low": "⚪ LOW"}
NAME_LIMIT = 200
SECONDS_PER_MINUTE = 60
SECONDS_PER_HOUR = 3600
SOMEONE_IN = {Compare.GT.value: 0.0, Compare.GTE.value: 1.0}
NOBODY_IN = {Compare.LT.value: 1.0, Compare.LTE.value: 0.0}


@dataclass(frozen=True)
class Facts:
    severity: str
    rule_name: str
    subject: str
    measure: str
    compare: str
    threshold: float
    value: float
    opened_at: datetime
    resolved_at: datetime | None = None
    items: tuple[str, ...] = ()


def _name(text: str) -> str:
    return escape(text[:NAME_LIMIT])


def meaning(facts: Facts) -> str:
    """One plain line, in the same words as the Today screen."""
    subject = _name(facts.subject)
    if facts.measure == "camera_health":
        return f"Camera offline: {subject}"
    if facts.measure == "people_still_in_zone":
        return f"{subject}: someone is not moving"
    if facts.measure == "people_missing_ppe":
        kit = f": {_name(', '.join(facts.items))}" if facts.items else ""
        return f"Safety kit missing{kit} ({subject})"
    if facts.measure == "people_in_zone":
        if SOMEONE_IN.get(facts.compare) == facts.threshold:
            return f"{subject}: someone inside"
        if NOBODY_IN.get(facts.compare) == facts.threshold:
            return f"{subject}: nobody there"
        return f"{subject}: people count is off ({facts.value:g} seen)"
    return f"{subject} needs a look"


def local_time(moment: datetime, timezone: str) -> str:
    try:
        zone = ZoneInfo(timezone)
    except ZoneInfoNotFoundError:
        zone = ZoneInfo("UTC")
    return moment.astimezone(zone).strftime("%H:%M:%S")


def duration(seconds: float) -> str:
    total = max(0, int(seconds))
    hours, rest = divmod(total, SECONDS_PER_HOUR)
    minutes, secs = divmod(rest, SECONDS_PER_MINUTE)
    if hours:
        return f"{hours} h {minutes} min"
    if minutes:
        return f"{minutes} min {secs} s"
    return f"{secs} s"


def opened_text(facts: Facts, timezone: str, link: str) -> str:
    marker = PRIORITY.get(facts.severity, "⚪")
    return (
        f"{marker} <b>{_name(facts.rule_name)}</b>\n"
        f"{meaning(facts)}\n"
        f"{local_time(facts.opened_at, timezone)}\n"
        f"{escape(link)}"
    )


def closed_text(facts: Facts) -> str:
    ended = facts.resolved_at or facts.opened_at
    length = duration((ended - facts.opened_at).total_seconds())
    return f"✅ Cleared: {_name(facts.rule_name)} ({length})"
