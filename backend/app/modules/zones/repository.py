from __future__ import annotations

import uuid
from collections.abc import Sequence

from sqlalchemy import delete as sa_delete
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.modules.zones.models import FootPoint, Zone, ZoneCamera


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


async def links(session: AsyncSession, site_id: uuid.UUID) -> Sequence[tuple[uuid.UUID, uuid.UUID]]:
    """(zone key, camera id) over every version of the site."""
    query = select(Zone.zone_key, ZoneCamera.camera_id).join(ZoneCamera, ZoneCamera.zone_id == Zone.id)
    return (await session.execute(query.where(Zone.site_id == site_id).distinct())).tuples().all()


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
