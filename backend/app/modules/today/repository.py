"""Reads of the event tables for the Today screen. Read only."""

from __future__ import annotations

import uuid
from collections.abc import Sequence
from datetime import datetime

from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.core.site_models import Site
from contracts.db.tables import camera_health_periods, vision_watermarks, zone_samples, zone_state_periods
from contracts.vision import HealthReason

BLOCKED = HealthReason.BLOCKED.value


async def state_periods(
    session: AsyncSession, site_id: uuid.UUID, since: datetime
) -> Sequence[tuple[uuid.UUID, str, datetime, datetime | None]]:
    """Periods that were open at any time after `since`, oldest first."""
    t = zone_state_periods.c
    query = (
        select(t.zone_key, t.state, t.started_at, t.ended_at)
        .where(t.site_id == site_id, or_(t.ended_at.is_(None), t.ended_at > since))
        .order_by(t.started_at)
    )
    return (await session.execute(query)).tuples().all()


async def healthy_camera_ids(session: AsyncSession, site_id: uuid.UUID) -> set[uuid.UUID]:
    """Cameras whose open health period says healthy, or only partly covered (D70): then vision has already
    made the covered zones Unknown and the others count. No open period means not known healthy."""
    t = camera_health_periods.c
    query = select(t.camera_id).where(
        t.site_id == site_id, t.ended_at.is_(None), or_(t.healthy.is_(True), t.reason == BLOCKED)
    )
    return set((await session.scalars(query)).all())


async def health_periods(
    session: AsyncSession, site_id: uuid.UUID, since: datetime
) -> Sequence[tuple[uuid.UUID, bool, str | None, datetime, datetime | None]]:
    """Health periods open at any time after `since`, oldest first."""
    t = camera_health_periods.c
    query = (
        select(t.camera_id, t.healthy, t.reason, t.started_at, t.ended_at)
        .where(t.site_id == site_id, or_(t.ended_at.is_(None), t.ended_at > since))
        .order_by(t.started_at)
    )
    return (await session.execute(query)).tuples().all()


async def last_seen(session: AsyncSession, site_id: uuid.UUID) -> dict[uuid.UUID, datetime]:
    """Latest frame time vision saved per camera (its watermark)."""
    t = vision_watermarks.c
    query = select(t.camera_id, t.last_ts).where(t.site_id == site_id)
    return dict((await session.execute(query)).tuples().all())


async def site_timezone(session: AsyncSession, site_id: uuid.UUID) -> str | None:
    return await session.scalar(select(Site.timezone).where(Site.id == site_id))


async def latest_counts(
    session: AsyncSession, site_id: uuid.UUID, since: datetime
) -> dict[uuid.UUID, int | None]:
    """The newest saved count per zone since `since` (vision saves one when the count changes)."""
    t = zone_samples.c
    query = (
        select(t.zone_key, t.count)
        .where(t.site_id == site_id, t.ts >= since)
        .distinct(t.zone_key)
        .order_by(t.zone_key, t.ts.desc())
    )
    return dict((await session.execute(query)).tuples().all())
