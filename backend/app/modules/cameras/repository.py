from __future__ import annotations

import uuid

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.modules.cameras.models import Camera


async def get(session: AsyncSession, site_id: uuid.UUID, camera_id: uuid.UUID) -> Camera | None:
    return await session.scalar(select(Camera).where(Camera.site_id == site_id, Camera.id == camera_id))


async def get_by_name(session: AsyncSession, site_id: uuid.UUID, name: str) -> Camera | None:
    return await session.scalar(select(Camera).where(Camera.site_id == site_id, Camera.name == name))


async def add(session: AsyncSession, camera: Camera) -> Camera:
    session.add(camera)
    await session.flush()
    return camera
