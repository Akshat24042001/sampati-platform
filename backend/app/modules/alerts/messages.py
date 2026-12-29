"""Alert message text (plain, short, Telegram HTML). Pure functions, no database."""

from __future__ import annotations

import json
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime
from functools import lru_cache
from html import escape
from pathlib import Path
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from contracts.rules import Compare

DEFAULT_LANGUAGE = "en"  # look.language
LANG_DIR = Path(__file__).parent / "lang"
SEVERITIES = ("high", "medium", "low")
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
    blocked_percent: int = 0  # how much of the camera view is covered (D70); 0 when that is not why
    blocked_by: str | None = None  # named by the AI look, one of its known words


@lru_cache
def words(lang: str) -> dict[str, str]:
    """The message texts of one language. An unknown language, or a missing line, reads in English."""
    path = LANG_DIR / f"{lang}.json"
    own = json.loads(path.read_text(encoding="utf-8")) if path.is_file() else {}
    base = json.loads((LANG_DIR / f"{DEFAULT_LANGUAGE}.json").read_text(encoding="utf-8"))
    return {**base, **own}


def _marker(severity: str, lang: str) -> str:
    return words(lang)[f"priority.{severity}"] if severity in SEVERITIES else "⚪"


def _name(text: str) -> str:
    return escape(text[:NAME_LIMIT])


def meaning(facts: Facts, lang: str = DEFAULT_LANGUAGE) -> str:
    """One plain line, in the same words as the Today screen."""
    text, subject = words(lang), _name(facts.subject)
    counted = {"vehicles_in_zone": "vehicle", "animals_in_zone": "animal"}
    seen = {"people_near_vehicle": "near_vehicle", "people_still_in_zone": "still"}
    if facts.measure == "camera_health" and facts.blocked_percent:
        line = text["blocked"].format(subject=subject, percent=facts.blocked_percent)
        thing = text.get(f"thing.{facts.blocked_by}")
        return f"{line}\n{text['blocked_by'].format(thing=thing)}" if thing else line
    if facts.measure == "camera_health":
        return text["camera"].format(subject=subject)
    if facts.measure in counted:
        return text[counted[facts.measure]].format(subject=subject, count=f"{facts.value:g}")
    if facts.measure in seen:
        return text[seen[facts.measure]].format(subject=subject, seen=_seen(facts.value, lang))
    if facts.measure == "people_missing_ppe":
        kit = f": {_name(', '.join(facts.items))}" if facts.items else ""
        return text["kit"].format(subject=subject, kit=kit, seen=_seen(facts.value, lang))
    if facts.measure == "people_in_zone":
        return _people(facts, subject, lang)
    return text["look"].format(subject=subject)


def _seen(count: float, lang: str) -> str:
    if count <= 0:
        return words(lang)["nobody"]
    return words(lang)["one_person"] if count == 1 else words(lang)["people"].format(count=f"{count:g}")


def _people(facts: Facts, subject: str, lang: str) -> str:
    """A headline, then one line with what was seen and what the rule allows."""
    lower = facts.threshold if facts.compare == Compare.LT.value else facts.threshold + 1
    upper = facts.threshold if facts.compare == Compare.GT.value else facts.threshold - 1
    if facts.compare == Compare.EQ.value:
        name = "only_one" if facts.threshold == 1 else "exactly"
    elif SOMEONE_IN.get(facts.compare) == facts.threshold:
        name = "entered"
    elif NOBODY_IN.get(facts.compare) == facts.threshold:
        name = "empty"
    elif facts.compare in (Compare.GT.value, Compare.GTE.value):
        name = "too_many"
    else:
        name = "too_few"
    return words(lang)[name].format(
        subject=subject,
        seen=_seen(facts.value, lang),
        limit=f"{facts.threshold:g}",
        min=f"{lower:g}",
        max=f"{upper:g}",
    )


def headline(facts: Facts, lang: str = DEFAULT_LANGUAGE) -> str:
    """The first line of `meaning`, such as "Someone entered Window side"."""
    return meaning(facts, lang).split("\n", 1)[0]


def _period(minutes: int, lang: str) -> str:
    if minutes == SECONDS_PER_MINUTE:
        return words(lang)["period.hour"]
    if minutes % SECONDS_PER_MINUTE == 0:
        return words(lang)["period.hours"].format(count=minutes // SECONDS_PER_MINUTE)
    return words(lang)["period.minutes"].format(count=minutes)


def summary_text(
    counts: Sequence[tuple[str, int]], minutes: int, link: str, lang: str = DEFAULT_LANGUAGE
) -> str:
    """One plain message for alerts held back by the hourly limit (D45). Headlines are already escaped."""
    total = sum(n for _, n in counts)
    parts = ", ".join(f"{text} {TIMES}{n}" for text, n in counts)
    line = words(lang)["held_one" if total == 1 else "held_many"]
    return f"{line.format(total=total, period=_period(minutes, lang), parts=parts)}\n{escape(link)}"


def _local(moment: datetime, timezone: str) -> datetime:
    try:
        return moment.astimezone(ZoneInfo(timezone))
    except ZoneInfoNotFoundError:
        return moment.astimezone(ZoneInfo("UTC"))


def local_time(moment: datetime, timezone: str) -> str:
    return _local(moment, timezone).strftime("%H:%M:%S")


def day_time(moment: datetime, timezone: str, lang: str = DEFAULT_LANGUAGE) -> str:
    """Such as "23 Dec, 21:14"."""
    return _local(moment, timezone).strftime(words(lang)["day_time"])


@dataclass(frozen=True)
class Away:
    """The time Sampati was off, as checked afterwards (D53)."""

    start: datetime
    end: datetime
    no_video_seconds: int
    failed_cameras: int


def away_text(
    found: Sequence[Facts], away: Away, timezone: str, link: str, lang: str = DEFAULT_LANGUAGE
) -> str:
    """One summary of what saved video showed for the time Sampati was off, high priority first."""
    text = words(lang)
    name = "away_nothing" if not found else "away_one" if len(found) == 1 else "away_many"
    head = text[name].format(
        start=day_time(away.start, timezone, lang),
        end=day_time(away.end, timezone, lang),
        count=len(found),
    )
    order = sorted(found, key=lambda f: (f.severity != "high", f.opened_at))
    lines = [
        f"{_marker(f.severity, lang)[0]} {day_time(f.opened_at, timezone, lang)} {headline(f, lang)}"
        for f in order[:LATE_LINES]
    ]
    if len(order) > LATE_LINES:
        lines.append(text["and_more"].format(count=len(order) - LATE_LINES))
    if away.no_video_seconds >= SECONDS_PER_MINUTE:
        lines.append(text["no_video"].format(length=duration(away.no_video_seconds, lang)))
    if away.failed_cameras:
        lines.append(text["failed_cameras"].format(count=away.failed_cameras))
    return "\n".join([head, *lines, escape(link)])


def duration(seconds: float, lang: str = DEFAULT_LANGUAGE) -> str:
    total = max(0, int(seconds))
    hours, rest = divmod(total, SECONDS_PER_HOUR)
    minutes, secs = divmod(rest, SECONDS_PER_MINUTE)
    name = "hours_minutes" if hours else "minutes_seconds" if minutes else "seconds"
    return words(lang)[name].format(hours=hours, minutes=minutes, seconds=secs)


def opened_text(facts: Facts, timezone: str, link: str, lang: str = DEFAULT_LANGUAGE) -> str:
    when = local_time(facts.opened_at, timezone)
    if facts.found_late:
        when = words(lang)["found_late"].format(when=day_time(facts.opened_at, timezone, lang))
    head = f"{_marker(facts.severity, lang)} <b>{_name(facts.rule_name)}</b>"
    return f"{head}\n{meaning(facts, lang)}\n{when}\n{escape(link)}"


def closed_text(facts: Facts, lang: str = DEFAULT_LANGUAGE) -> str:
    ended = facts.resolved_at or facts.opened_at
    length = duration((ended - facts.opened_at).total_seconds(), lang)
    return words(lang)["cleared"].format(rule=_name(facts.rule_name), length=length)
