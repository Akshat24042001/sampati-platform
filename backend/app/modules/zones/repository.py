from __future__ import annotations

import uuid
from collections.abc import Sequence

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.modules.zones.models import Zone, ZoneCamera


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
