"""Alert message text (plain, short, Telegram HTML). Pure functions, no database."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime
from html import escape
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from contracts.rules import Compare

PRIORITY = {"high": "🔴 HIGH", "medium": "🟠 MEDIUM", "low": "⚪ LOW"}
NAME_LIMIT = 200
TIMES = "\u00d7"  # the multiplication sign in "x5"
LATE_LINES = 15  # alerts named in one "while Sampati was off" message; the rest are counted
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
    found_late: bool = False


def _name(text: str) -> str:
    return escape(text[:NAME_LIMIT])


def meaning(facts: Facts) -> str:
    """One plain line, in the same words as the Today screen."""
    subject = _name(facts.subject)
    if facts.measure == "camera_health":
        return f"Camera cannot see {subject}"
    if facts.measure == "vehicles_in_zone":
        return f"Vehicle in {subject}\n{facts.value:g} seen."
    if facts.measure == "animals_in_zone":
        return f"Animal in {subject}\n{facts.value:g} seen."
    if facts.measure == "people_near_vehicle":
        return f"Person near a vehicle in {subject}\n{_seen(facts.value)} on foot."
    if facts.measure == "people_still_in_zone":
        return f"Someone has not moved in {subject}\n{_seen(facts.value)} not moving."
    if facts.measure == "people_missing_ppe":
        kit = f": {_name(', '.join(facts.items))}" if facts.items else ""
        return f"Safety kit missing in {subject}{kit}\n{_seen(facts.value)} without the kit."
    if facts.measure == "people_in_zone":
        return _people(facts, subject)
    return f"{subject} needs a look"


def _seen(count: float) -> str:
    if count <= 0:
        return "Nobody"
    return "1 person" if count == 1 else f"{count:g} people"


def _people(facts: Facts, subject: str) -> str:
    """A headline, then one line with what was seen and what the rule allows."""
    lower = facts.threshold if facts.compare == Compare.LT.value else facts.threshold + 1
    upper = facts.threshold if facts.compare == Compare.GT.value else facts.threshold - 1
    if facts.compare == Compare.EQ.value:
        if facts.threshold == 1:
            return f"Only one person in {subject}\n1 person seen. Nobody should work here alone."
        return f"Exactly {facts.threshold:g} people in {subject}\n{_seen(facts.value)} seen."
    if SOMEONE_IN.get(facts.compare) == facts.threshold:
        return f"Someone entered {subject}\n{_seen(facts.value)} seen inside. Nobody is allowed here."
    if NOBODY_IN.get(facts.compare) == facts.threshold:
        return f"Nobody in {subject}\nNobody seen. At least {lower:g} should be here."
    if facts.compare in (Compare.GT.value, Compare.GTE.value):
        return f"Too many people in {subject}\n{_seen(facts.value)} seen. Allowed up to {upper:g}."
    return f"Too few people in {subject}\n{_seen(facts.value)} seen. Needs at least {lower:g}."


def headline(facts: Facts) -> str:
    """The first line of `meaning`, such as "Someone entered Window side"."""
    return meaning(facts).split("\n", 1)[0]


def _period(minutes: int) -> str:
    if minutes == SECONDS_PER_MINUTE:
        return "hour"
    if minutes % SECONDS_PER_MINUTE == 0:
        return f"{minutes // SECONDS_PER_MINUTE} hours"
    return f"{minutes} minutes"


def summary_text(counts: Sequence[tuple[str, int]], minutes: int, link: str) -> str:
    """One plain message for alerts held back by the hourly limit (D45). Headlines are already escaped."""
    total = sum(n for _, n in counts)
    noun = "alert" if total == 1 else "alerts"
    parts = ", ".join(f"{text} {TIMES}{n}" for text, n in counts)
    return (
        f"Held back {total} {noun} in the last {_period(minutes)}: {parts}. Open Sampati to see them.\n"
        f"{escape(link)}"
    )


def _local(moment: datetime, timezone: str) -> datetime:
    try:
        return moment.astimezone(ZoneInfo(timezone))
    except ZoneInfoNotFoundError:
        return moment.astimezone(ZoneInfo("UTC"))


def local_time(moment: datetime, timezone: str) -> str:
    return _local(moment, timezone).strftime("%H:%M:%S")


def day_time(moment: datetime, timezone: str) -> str:
    """Such as "23 Dec, 21:14"."""
    return _local(moment, timezone).strftime("%d %b, %H:%M")


@dataclass(frozen=True)
class Away:
    """The time Sampati was off, as checked afterwards (D53)."""

    start: datetime
    end: datetime
    no_video_seconds: int
    failed_cameras: int


def away_text(found: Sequence[Facts], away: Away, timezone: str, link: str) -> str:
    """One summary of what saved video showed for the time Sampati was off, high priority first."""
    head = f"While Sampati was off ({day_time(away.start, timezone)} to {day_time(away.end, timezone)}), " + (
        "nothing was found." if not found else f"{len(found)} thing{'s' * (len(found) > 1)} happened:"
    )
    order = sorted(found, key=lambda f: (f.severity != "high", f.opened_at))
    lines = [
        f"{PRIORITY.get(f.severity, '⚪')[0]} {day_time(f.opened_at, timezone)} {headline(f)}"
        for f in order[:LATE_LINES]
    ]
    if len(order) > LATE_LINES:
        lines.append(f"and {len(order) - LATE_LINES} more")
    if away.no_video_seconds >= SECONDS_PER_MINUTE:
        missing = duration(away.no_video_seconds)
        lines.append(f"There was no saved video for up to {missing}, so that time could not be checked.")
    if away.failed_cameras:
        lines.append(f"Cameras that could not be checked: {away.failed_cameras}.")
    return "\n".join([head, *lines, escape(link)])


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
    when = local_time(facts.opened_at, timezone)
    if facts.found_late:
        when = f"Found later in saved video. It happened on {day_time(facts.opened_at, timezone)}."
    return f"{marker} <b>{_name(facts.rule_name)}</b>\n{meaning(facts)}\n{when}\n{escape(link)}"


def closed_text(facts: Facts) -> str:
    ended = facts.resolved_at or facts.opened_at
    length = duration((ended - facts.opened_at).total_seconds())
    return f"✅ Cleared: {_name(facts.rule_name)} ({length})"
