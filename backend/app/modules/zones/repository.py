from __future__ import annotations

import uuid
from collections.abc import Sequence
from datetime import datetime

from sqlalchemy import delete as sa_delete
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.modules.zones.models import FootPoint, Zone, ZoneCamera
from contracts.db.tables import zone_samples

MIDDLE = 0.5
HIGH = 0.9


async def add(session: AsyncSession, zone: Zone, camera_ids: Sequence[uuid.UUID]) -> Zone:
    session.add(zone)
    await session.flush()
    session.add_all(ZoneCamera(zone_id=zone.id, camera_id=c) for c in camera_ids)
    await session.flush()
    return zone


async def list_for_version(session: AsyncSession, version_id: uuid.UUID) -> Sequence[Zone]:
    stmt = select(Zone).where(Zone.config_version_id == version_id).order_by(Zone.created_at, Zone.id)
    return (await session.scalars(stmt)).all()


async def camera_ids(session: AsyncSession, zone_id: uuid.UUID) -> Sequence[uuid.UUID]:
    return (await session.scalars(select(ZoneCamera.camera_id).where(ZoneCamera.zone_id == zone_id))).all()


async def key_exists(session: AsyncSession, site_id: uuid.UUID, zone_key: uuid.UUID) -> bool:
    found = await session.scalar(
        select(Zone.id).where(Zone.site_id == site_id, Zone.zone_key == zone_key).limit(1)
    )
    return found is not None


async def get_by_key(session: AsyncSession, version_id: uuid.UUID, zone_key: uuid.UUID) -> Zone | None:
    stmt = select(Zone).where(Zone.config_version_id == version_id, Zone.zone_key == zone_key)
    return await session.scalar(stmt)


async def delete(session: AsyncSession, zone: Zone) -> None:
    await session.execute(sa_delete(ZoneCamera).where(ZoneCamera.zone_id == zone.id))
    await session.delete(zone)
    await session.flush()


async def for_camera(session: AsyncSession, version_id: uuid.UUID, camera_id: uuid.UUID) -> Sequence[Zone]:
    stmt = (
        select(Zone)
        .join(ZoneCamera, ZoneCamera.zone_id == Zone.id)
        .where(Zone.config_version_id == version_id, ZoneCamera.camera_id == camera_id)
        .order_by(Zone.created_at, Zone.id)
    )
    return (await session.scalars(stmt)).all()


async def feet(session: AsyncSession, site_id: uuid.UUID, camera_id: uuid.UUID) -> Sequence[FootPoint]:
    stmt = select(FootPoint).where(FootPoint.site_id == site_id, FootPoint.camera_id == camera_id)
    return (await session.scalars(stmt)).all()


async def name_of_key(session: AsyncSession, zone_key: uuid.UUID) -> str | None:
    """The name in the newest version that has this zone."""
    query = select(Zone.name).where(Zone.zone_key == zone_key).order_by(Zone.created_at.desc()).limit(1)
    return await session.scalar(query)


async def typical_counts(
    session: AsyncSession, site_id: uuid.UUID, zone_key: uuid.UUID, since: datetime, until: datetime
) -> tuple[int, int, int | None, int | None, int | None]:
    """All samples, known samples, then the middle, 90th and highest count in the hours with people.

    An hour counts when anyone was seen in it, so nights and closed days do not pull the numbers down.
    """
    t = zone_samples.c
    mine = (t.site_id == site_id, t.zone_key == zone_key, t.ts >= since, t.ts <= until)
    total, known = (await session.execute(select(func.count(), func.count(t.count)).where(*mine))).one()
    hour = func.date_trunc("hour", t.ts)
    busy = select(hour).where(*mine, t.count.is_not(None)).group_by(hour).having(func.max(t.count) > 0)
    stats = select(
        func.percentile_disc(MIDDLE).within_group(t.count),
        func.percentile_disc(HIGH).within_group(t.count),
        func.max(t.count),
    ).where(*mine, t.count.is_not(None), hour.in_(busy))
    p50, p90, top = (await session.execute(stats)).one()
    return int(total), int(known), p50, p90, top
