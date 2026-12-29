"""Reports over a range of local days (D44). Counts per zone, camera and priority, never per person.

Days are local days in the site time zone: `from_day` 00:00 to the midnight after `to_day`, turned
into UTC once so every query filters a plain time range. The previous period is the same number of
days just before `from_day`. Time with no recorded state is Unknown, never Empty, and a sample whose
count is null (camera could not see) is left out of the averages, never counted as zero.
"""

from __future__ import annotations

import uuid
from collections import defaultdict
from datetime import UTC, date, datetime, time, timedelta
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.core.errors import AppError
from backend.app.core.security import utcnow
from backend.app.modules.cameras import service as cameras
from backend.app.modules.insights import repository
from backend.app.modules.insights.repository import AlertFilter
from backend.app.modules.insights.schemas import (
    AlertKind,
    BusyZoneOut,
    CameraUptimeOut,
    DayOut,
    InsightsOut,
    KindOut,
    StateSecondsOut,
    TotalsOut,
    ZoneAlertsOut,
    ZoneStateTimeOut,
)
from backend.app.modules.rules import service as versions
from backend.app.modules.settings import service as settings_service
from backend.app.modules.zones import service as zones

DEFAULT_TIMEZONE = "Asia/Kolkata"
MAX_DAYS_KEY = "reports.max_days"
HOURS = 24
SECONDS_PER_MINUTE = 60
UNKNOWN = "unknown"
SEVERITIES = ("high", "medium", "low")
BAD_ORDER = "The start date must be on or before the end date."
TOO_LONG = "Pick at most {days} days."

# Alert kind from what the rule watched. Same mapping as peopleTitle in frontend/src/features/today/format.ts:
# people_in_zone above 0 (or at least 1) is "someone entered", below 1 (or at most 0) is "nobody there",
# any other upper limit is "too many", any other lower limit is "too few", and "equal to" is "exact count".
MEASURE_KINDS: dict[str, AlertKind] = {
    "people_still_in_zone": "not_moving",
    "people_missing_ppe": "safety_kit",
    "camera_health": "camera",
    "vehicles_in_zone": "vehicle",
    "animals_in_zone": "animal",
    "people_near_vehicle": "near_vehicle",
}


def alert_kind(measure: str, compare: str, threshold: float) -> AlertKind:
    if measure != "people_in_zone":
        return MEASURE_KINDS.get(measure, "other")
    if (compare == "gt" and threshold == 0) or (compare == "gte" and threshold == 1):
        return "someone_entered"
    if (compare == "lt" and threshold == 1) or (compare == "lte" and threshold == 0):
        return "nobody_there"
    if compare in ("gt", "gte"):
        return "too_many"
    if compare in ("lt", "lte"):
        return "too_few"
    if compare == "eq":
        return "exact_count"
    return "other"


def local_midnight(day: date, timezone: str) -> datetime:
    """00:00 of `day` in `timezone`, in UTC."""
    try:
        zone = ZoneInfo(timezone)
    except ZoneInfoNotFoundError:
        zone = ZoneInfo(DEFAULT_TIMEZONE)
    return datetime.combine(day, time.min, tzinfo=zone).astimezone(UTC)


def _share(part: float, whole: float) -> float | None:
    return part / whole if whole > 0 else None


async def _totals(session: AsyncSession, f: AlertFilter) -> TotalsOut:
    row = await repository.alert_totals(session, f)
    median = row["median_seconds"]
    return TotalsOut(
        alerts=row["alerts"],
        high=row["high"],
        medium=row["medium"],
        low=row["low"],
        acknowledged_share=_share(row["acknowledged"], row["alerts"]),
        median_minutes_to_acknowledge=None if median is None else float(median) / SECONDS_PER_MINUTE,
        false_alarm_share=_share(row["false_marked"], row["marked"]),
    )


async def _per_day(session: AsyncSession, f: AlertFilter, tz: str, first: date, last: date) -> list[DayOut]:
    counts: dict[date, dict[str, int]] = defaultdict(dict)
    for day, severity, n in await repository.alerts_per_day(session, f, tz):
        counts[day][severity] = n
    days = [first + timedelta(days=i) for i in range((last - first).days + 1)]
    return [DayOut(day=d, **{s: counts[d].get(s, 0) for s in SEVERITIES}) for d in days]


async def _by_type(session: AsyncSession, f: AlertFilter) -> list[KindOut]:
    totals: dict[AlertKind, int] = defaultdict(int)
    for measure, compare, threshold, n in await repository.alerts_by_shape(session, f):
        totals[alert_kind(measure, compare, threshold)] += n
    return sorted((KindOut(kind=k, alerts=n) for k, n in totals.items()), key=lambda k: -k.alerts)


async def _by_zone(session: AsyncSession, f: AlertFilter, names: dict[uuid.UUID, str]) -> list[ZoneAlertsOut]:
    out: list[ZoneAlertsOut] = []
    for subject, n in await repository.alerts_by_subject(session, f):
        name = (
            names.get(subject)
            or await zones.name_of(session, subject)
            or await cameras.name_of(session, subject)
        )
        out.append(ZoneAlertsOut(zone_key=subject, name=name, alerts=n))
    return out


async def _busy_hours(
    session: AsyncSession, f: AlertFilter, tz: str, names: dict[uuid.UUID, str]
) -> list[BusyZoneOut]:
    hours: dict[uuid.UUID, list[float | None]] = {k: [None] * HOURS for k in names}
    known: dict[uuid.UUID, list[int]] = {k: [0, 0] for k in names}
    for zone_key, hour, average, seen, total in await repository.hourly_people(session, f, tz):
        if zone_key not in names:
            continue
        hours[zone_key][hour] = average
        known[zone_key][0] += seen
        known[zone_key][1] += total
    return [
        BusyZoneOut(zone_key=k, name=n, hours=hours[k], known_share=_share(*known[k]))
        for k, n in names.items()
    ]


async def _state_time(
    session: AsyncSession, f: AlertFilter, span: float, names: dict[uuid.UUID, str]
) -> list[ZoneStateTimeOut]:
    seconds: dict[uuid.UUID, dict[str, float]] = {k: {} for k in names}
    for zone_key, state, n in await repository.state_seconds(session, f):
        if zone_key in seconds:
            seconds[zone_key][state] = seconds[zone_key].get(state, 0.0) + n
    out: list[ZoneStateTimeOut] = []
    for key, name in names.items():
        per = seconds[key]
        missing = span - sum(per.values())
        if missing > 0:
            per[UNKNOWN] = per.get(UNKNOWN, 0.0) + missing
        states = [StateSecondsOut(state=s, seconds=n) for s, n in per.items()]  # type: ignore[arg-type]
        out.append(ZoneStateTimeOut(zone_key=key, name=name, states=states))
    return out


async def _uptime(session: AsyncSession, f: AlertFilter, span: float) -> list[CameraUptimeOut]:
    healthy: dict[uuid.UUID, float] = defaultdict(float)
    for camera_id, is_healthy, n in await repository.health_seconds(session, f):
        healthy[camera_id] += n if is_healthy else 0.0
    removed = await cameras.removed_ids(session, f.site_id)
    out = [
        CameraUptimeOut(
            camera_id=c, name=await cameras.name_of(session, c), healthy_share=_share(n, span) or 0.0
        )
        for c, n in healthy.items()
        if c not in removed and (f.subjects is None or c in f.subjects)
    ]
    return sorted(out, key=lambda c: c.healthy_share)


async def _zone_names(
    session: AsyncSession, site_id: uuid.UUID, zone_key: uuid.UUID | None
) -> dict[uuid.UUID, str]:
    version = await versions.latest_published(session, site_id)
    if version is None:
        return {}
    rows = await zones.visible_for_version(session, site_id, version.id)
    return {z.zone_key: z.name for z in rows if zone_key is None or z.zone_key == zone_key}


async def _check_range(session: AsyncSession, site_id: uuid.UUID, first: date, last: date) -> None:
    if first > last:
        raise AppError(BAD_ORDER)
    limit, _ = await settings_service.effective(session, site_id, MAX_DAYS_KEY)
    if (last - first).days + 1 > int(limit or 0):
        raise AppError(TOO_LONG.format(days=limit))


async def insights(
    session: AsyncSession,
    first: date,
    last: date,
    *,
    zone_key: uuid.UUID | None = None,
    severity: str | None = None,
    subjects: frozenset[uuid.UUID] | None = None,
    now: datetime | None = None,
) -> InsightsOut:
    site_id = await settings_service.require_site(session)
    await _check_range(session, site_id, first, last)
    now = now or utcnow()
    tz = await repository.site_timezone(session, site_id) or DEFAULT_TIMEZONE
    start, end = local_midnight(first, tz), local_midnight(last + timedelta(days=1), tz)
    alerts = AlertFilter(site_id, start, end, zone_key, severity, subjects)
    length = timedelta(days=(last - first).days + 1)
    before = AlertFilter(site_id, local_midnight(first - length, tz), start, zone_key, severity, subjects)
    seen = AlertFilter(site_id, start, max(start, min(end, now)), zone_key, subjects=subjects)
    span = (seen.end - seen.start).total_seconds()
    names = await _zone_names(session, site_id, zone_key)
    names = {k: n for k, n in names.items() if subjects is None or k in subjects}
    return InsightsOut(
        from_day=first,
        to_day=last,
        timezone=tz,
        totals=await _totals(session, alerts),
        previous=await _totals(session, before),
        per_day=await _per_day(session, alerts, tz, first, last),
        by_type=await _by_type(session, alerts),
        by_zone=await _by_zone(session, alerts, names),
        busy_hours=await _busy_hours(session, seen, tz, names),
        state_time=await _state_time(session, seen, span, names),
        camera_uptime=await _uptime(session, seen, span),
    )
