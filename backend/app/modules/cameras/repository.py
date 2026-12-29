from __future__ import annotations

import uuid
from collections.abc import Sequence

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.modules.cameras.models import Camera


async def get(session: AsyncSession, site_id: uuid.UUID, camera_id: uuid.UUID) -> Camera | None:
    return await session.scalar(
        select(Camera).where(Camera.site_id == site_id, Camera.id == camera_id, Camera.deleted_at.is_(None))
    )


async def get_by_name(session: AsyncSession, site_id: uuid.UUID, name: str) -> Camera | None:
    """Includes removed cameras: the name stays taken, so the demo seed does not add one again."""
    return await session.scalar(select(Camera).where(Camera.site_id == site_id, Camera.name == name))


async def enabled_ids(session: AsyncSession, ids: list[uuid.UUID]) -> set[uuid.UUID]:
    query = select(Camera.id).where(Camera.id.in_(ids), Camera.enabled.is_(True), Camera.deleted_at.is_(None))
    return set((await session.scalars(query)).all())


async def add(session: AsyncSession, camera: Camera) -> Camera:
    session.add(camera)
    await session.flush()
    return camera


async def list_all(session: AsyncSession, site_id: uuid.UUID) -> Sequence[Camera]:
    return (
        await session.scalars(
            select(Camera).where(Camera.site_id == site_id, Camera.deleted_at.is_(None)).order_by(Camera.name)
        )
    ).all()


async def count(session: AsyncSession) -> int:
    return int(await session.scalar(select(func.count(Camera.id)).where(Camera.deleted_at.is_(None))) or 0)


async def name_of(session: AsyncSession, camera_id: uuid.UUID) -> str | None:
    return await session.scalar(select(Camera.name).where(Camera.id == camera_id))


async def removed_ids(session: AsyncSession, site_id: uuid.UUID) -> set[uuid.UUID]:
    query = select(Camera.id).where(Camera.site_id == site_id, Camera.deleted_at.is_not(None))
    return set((await session.scalars(query)).all())
