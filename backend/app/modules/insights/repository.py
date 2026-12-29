"""Aggregate reads for Reports. Read only. Every filter is a plain range on an indexed time column."""

from __future__ import annotations

import uuid
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date, datetime
from typing import Any

from sqlalchemy import (
    ColumnElement,
    Date,
    DateTime,
    Integer,
    RowMapping,
    Table,
    cast,
    func,
    literal,
    or_,
    select,
)
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.core.site_models import Site
from contracts.db.tables import camera_health_periods, incidents, zone_samples, zone_state_periods

MEDIAN = 0.5
FALSE_ALERT = "false_alert"


@dataclass(frozen=True)
class AlertFilter:
    """Alerts opened in [start, end), optionally for one zone and one priority."""

    site_id: uuid.UUID
    start: datetime
    end: datetime
    zone_key: uuid.UUID | None = None
    severity: str | None = None
    # Zones and cameras this person may see (D69). None means all.
    subjects: frozenset[uuid.UUID] | None = None


def _where(f: AlertFilter) -> list[ColumnElement[bool]]:
    t = incidents.c
    out = [t.site_id == f.site_id, t.opened_at >= f.start, t.opened_at < f.end]
    if f.zone_key is not None:
        out.append(t.subject_id == f.zone_key)
    if f.subjects is not None:
        out.append(t.subject_id.in_(f.subjects))
    if f.severity is not None:
        out.append(t.severity == f.severity)
    return out


async def site_timezone(session: AsyncSession, site_id: uuid.UUID) -> str | None:
    return await session.scalar(select(Site.timezone).where(Site.id == site_id))


async def alert_totals(session: AsyncSession, f: AlertFilter) -> RowMapping:
    """alerts, high, medium, low, acknowledged, median seconds to acknowledge, marked, marked false."""
    t = incidents.c
    wait = func.extract("epoch", t.acknowledged_at - t.opened_at)
    query = select(
        func.count().label("alerts"),
        func.count().filter(t.severity == "high").label("high"),
        func.count().filter(t.severity == "medium").label("medium"),
        func.count().filter(t.severity == "low").label("low"),
        func.count(t.acknowledged_at).label("acknowledged"),
        func.percentile_cont(MEDIAN).within_group(wait).label("median_seconds"),
        func.count(t.mark).label("marked"),
        func.count().filter(t.mark == FALSE_ALERT).label("false_marked"),
    ).where(*_where(f))
    return (await session.execute(query)).mappings().one()


async def alerts_per_day(session: AsyncSession, f: AlertFilter, tz: str) -> Sequence[tuple[date, str, int]]:
    """(local day, severity, alerts). Days with no alert are not returned."""
    t = incidents.c
    day = cast(func.timezone(tz, t.opened_at), Date).label("day")
    query = select(day, t.severity, func.count()).where(*_where(f)).group_by(day, t.severity)
    return (await session.execute(query)).tuples().all()


async def alerts_by_shape(session: AsyncSession, f: AlertFilter) -> Sequence[tuple[str, str, float, int]]:
    """(measure, compare, threshold, alerts): what the rule watched, for naming the kind."""
    t = incidents.c
    query = (
        select(t.measure, t["compare"], t.threshold, func.count())
        .where(*_where(f))
        .group_by(t.measure, t["compare"], t.threshold)
    )
    return (await session.execute(query)).tuples().all()


async def alerts_by_subject(session: AsyncSession, f: AlertFilter) -> Sequence[tuple[uuid.UUID, int]]:
    t = incidents.c
    n = func.count().label("n")
    query = select(t.subject_id, n).where(*_where(f)).group_by(t.subject_id).order_by(n.desc())
    return (await session.execute(query)).tuples().all()


async def hourly_people(
    session: AsyncSession, f: AlertFilter, tz: str
) -> Sequence[tuple[uuid.UUID, int, float | None, int, int]]:
    """(zone, local hour, average count, known samples, all samples). Null counts are not averaged."""
    t = zone_samples.c
    hour = cast(func.extract("hour", func.timezone(tz, t.ts)), Integer).label("hour")
    query = select(t.zone_key, hour, func.avg(t.count), func.count(t.count), func.count()).where(
        t.site_id == f.site_id, t.ts >= f.start, t.ts < f.end
    )
    if f.zone_key is not None:
        query = query.where(t.zone_key == f.zone_key)
    query = query.group_by(t.zone_key, hour)
    rows = (await session.execute(query)).tuples().all()
    return [(z, int(h), None if a is None else float(a), k, n) for z, h, a, k, n in rows]


def _clipped(
    table: Table, start: datetime, end: datetime
) -> tuple[ColumnElement[Any], list[ColumnElement[bool]]]:
    """Seconds of each period inside [start, end); an open period runs to `end`."""
    t = table.c
    lo = literal(start, DateTime(timezone=True))
    hi = literal(end, DateTime(timezone=True))
    seconds = func.extract(
        "epoch", func.least(func.coalesce(t.ended_at, hi), hi) - func.greatest(t.started_at, lo)
    )
    where = [t.started_at < hi, or_(t.ended_at.is_(None), t.ended_at > lo)]
    return func.sum(seconds), where


async def state_seconds(session: AsyncSession, f: AlertFilter) -> Sequence[tuple[uuid.UUID, str, float]]:
    t = zone_state_periods.c
    total, where = _clipped(zone_state_periods, f.start, f.end)
    query = select(t.zone_key, t.state, total).where(t.site_id == f.site_id, *where)
    if f.zone_key is not None:
        query = query.where(t.zone_key == f.zone_key)
    rows = (await session.execute(query.group_by(t.zone_key, t.state))).tuples().all()
    return [(z, s, float(n or 0)) for z, s, n in rows]


async def health_seconds(session: AsyncSession, f: AlertFilter) -> Sequence[tuple[uuid.UUID, bool, float]]:
    t = camera_health_periods.c
    total, where = _clipped(camera_health_periods, f.start, f.end)
    query = select(t.camera_id, t.healthy, total).where(t.site_id == f.site_id, *where)
    rows = (await session.execute(query.group_by(t.camera_id, t.healthy))).tuples().all()
    return [(c, h, float(n or 0)) for c, h, n in rows]
