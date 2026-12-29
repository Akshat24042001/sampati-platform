"""alert_jobs and the incident lookups the worker needs."""

from __future__ import annotations

import uuid
from collections.abc import Sequence
from datetime import datetime

from sqlalchemy import ColumnElement, exists, func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.core.site_models import Site
from backend.app.modules.alerts.models import AlertJob
from backend.app.modules.incidents.models import Incident

BATCH = 50


def _job_exists(channel: str, kind: str, *extra: ColumnElement[bool]) -> ColumnElement[bool]:
    return exists().where(
        AlertJob.incident_id == Incident.id,
        AlertJob.channel == channel,
        AlertJob.kind == kind,
        *extra,
    )


async def new_incidents(
    session: AsyncSession, channel: str, site_id: uuid.UUID, since: datetime
) -> Sequence[Incident]:
    """Alerts found late in saved video are told by `late.py`, never as if they were live (D53)."""
    query = (
        select(Incident)
        .where(
            Incident.site_id == site_id,
            Incident.opened_at >= since,
            Incident.found_late.is_(False),
            ~_job_exists(channel, "opened"),
        )
        .order_by(Incident.opened_at)
        .limit(BATCH)
    )
    return (await session.scalars(query)).all()


async def newly_resolved(
    session: AsyncSession, channel: str, site_id: uuid.UUID, since: datetime
) -> Sequence[Incident]:
    """Resolved incidents whose opening message went out and whose closing message is not queued."""
    query = (
        select(Incident)
        .where(
            Incident.site_id == site_id,
            Incident.status == "resolved",
            Incident.resolved_at >= since,
            _job_exists(channel, "opened", AlertJob.status == "sent"),
            ~_job_exists(channel, "closed"),
        )
        .order_by(Incident.resolved_at)
        .limit(BATCH)
    )
    return (await session.scalars(query)).all()


async def add_job(
    session: AsyncSession, channel: str, incident_id: uuid.UUID, kind: str, next_try_at: datetime
) -> uuid.UUID | None:
    """Insert unless the (incident, channel, kind) job exists. None when it did."""
    stmt = (
        insert(AlertJob)
        .values(
            id=uuid.uuid4(),
            incident_id=incident_id,
            channel=channel,
            kind=kind,
            status="pending",
            attempts=0,
            next_try_at=next_try_at,
        )
        .on_conflict_do_nothing(constraint="uq_alert_jobs_once")
        .returning(AlertJob.id)
    )
    return await session.scalar(stmt)


async def due_jobs(session: AsyncSession, channel: str, now: datetime) -> Sequence[AlertJob]:
    query = (
        select(AlertJob)
        .where(AlertJob.channel == channel, AlertJob.status == "pending", AlertJob.next_try_at <= now)
        .order_by(AlertJob.created_at, AlertJob.kind.desc())
        .limit(BATCH)
    )
    return (await session.scalars(query)).all()


async def incident(session: AsyncSession, incident_id: uuid.UUID) -> Incident | None:
    return await session.scalar(select(Incident).where(Incident.id == incident_id))


async def site_timezone(session: AsyncSession, site_id: uuid.UUID) -> str | None:
    return await session.scalar(select(Site.timezone).where(Site.id == site_id))


async def sent_since(session: AsyncSession, channel: str, since: datetime) -> int:
    """New-alert messages sent since `since` (D45). Cleared messages and summaries are not counted."""
    query = select(func.count()).where(
        AlertJob.channel == channel,
        AlertJob.kind == "opened",
        AlertJob.status == "sent",
        AlertJob.sent_at >= since,
    )
    return int(await session.scalar(query) or 0)


async def held_jobs(session: AsyncSession, channel: str) -> Sequence[AlertJob]:
    """Jobs held back by the hourly cap and not named in a summary yet, oldest first."""
    query = (
        select(AlertJob)
        .where(AlertJob.channel == channel, AlertJob.status == "held")
        .order_by(AlertJob.created_at)
        .limit(BATCH)
    )
    return (await session.scalars(query)).all()


async def with_job(
    session: AsyncSession, channel: str, incident_ids: Sequence[uuid.UUID], kind: str
) -> set[uuid.UUID]:
    """Which of these incidents already have a message of this kind on this channel, sent or waiting."""
    query = select(AlertJob.incident_id).where(
        AlertJob.incident_id.in_(incident_ids), AlertJob.channel == channel, AlertJob.kind == kind
    )
    return set((await session.scalars(query)).all())
