"""What to tell about the time Sampati was off, once its saved video has been checked (D53)."""

from __future__ import annotations

import uuid
from collections.abc import Sequence
from datetime import datetime, timedelta

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.modules.alerts import repository
from backend.app.modules.alerts.messages import Away
from backend.app.modules.health.models import CatchupJob
from backend.app.modules.incidents.models import Incident
from backend.app.modules.logs import service as audit

HIGH = "high"
ACTOR = "system:alerts"
OVER = ("done", "failed")
MAX_AGE = timedelta(hours=24)  # older results are on the Alerts screen; nobody needs a message any more
QUIET_TELL = timedelta(hours=1)  # "nothing was found" is worth a message only after a longer time off


async def finished(session: AsyncSession, site_id: uuid.UUID, now: datetime) -> Sequence[CatchupJob]:
    """Jobs not told yet. Empty while one is still being checked, so there is one summary, not five."""
    query = select(CatchupJob).where(CatchupJob.site_id == site_id, CatchupJob.told_at.is_(None))
    jobs = (await session.scalars(query)).all()
    if any(j.status not in OVER for j in jobs):
        return []
    return [j for j in jobs if j.finished_at is not None and now - j.finished_at <= MAX_AGE]


async def incidents_of(
    session: AsyncSession, site_id: uuid.UUID, jobs: Sequence[CatchupJob]
) -> Sequence[Incident]:
    query = (
        select(Incident)
        .where(
            Incident.site_id == site_id,
            Incident.found_late.is_(True),
            Incident.opened_at >= min(j.gap_start for j in jobs),
            Incident.opened_at <= max(j.gap_end for j in jobs),
        )
        .order_by(Incident.opened_at)
    )
    return (await session.scalars(query)).all()


async def next_high(
    session: AsyncSession, channel: str, site_id: uuid.UUID, now: datetime, cap: int | None
) -> Sequence[Incident]:
    """High priority alerts found late and not sent yet. They do not wait for the other cameras, which can
    take hours. At most `cap` for one time away; the summary names the rest."""
    query = select(CatchupJob).where(
        CatchupJob.site_id == site_id,
        CatchupJob.told_at.is_(None),
        CatchupJob.gap_end >= now - MAX_AGE,
    )
    jobs = (await session.scalars(query)).all()
    if not jobs:
        return []
    high = [i for i in await incidents_of(session, site_id, jobs) if i.severity == HIGH]
    sent = await repository.with_job(session, channel, [i.id for i in high], "opened")
    room = len(high) if cap is None else max(0, cap - len(sent))
    return [i for i in high if i.id not in sent][:room]


def worth_telling(jobs: Sequence[CatchupJob]) -> bool:
    return any(j.status == "failed" or j.gap_end - j.gap_start >= QUIET_TELL for j in jobs)


def away(jobs: Sequence[CatchupJob]) -> Away:
    return Away(
        start=min(j.gap_start for j in jobs),
        end=max(j.gap_end for j in jobs),
        no_video_seconds=max(j.no_video_seconds for j in jobs),
        failed_cameras=len({j.camera_id for j in jobs if j.status == "failed"}),
    )


async def mark_told(
    session: AsyncSession, site_id: uuid.UUID, jobs: Sequence[CatchupJob], now: datetime
) -> None:
    for job in jobs:
        job.told_at = now
        await audit.record(
            session,
            action="catchup.told",
            entity_type="catchup_job",
            entity_id=str(job.id),
            actor_label=ACTOR,
            site_id=site_id,
            new_value={"told_at": now.isoformat()},
        )
