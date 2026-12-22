"""What vision reports about itself (written by vision, read here)."""

from __future__ import annotations

import uuid

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.modules.health.models import VisionStatus


async def loaded_version(session: AsyncSession, site_id: uuid.UUID) -> int | None:
    """The published version number vision has loaded, or None when it has not said yet."""
    return await session.scalar(select(VisionStatus.loaded_version).where(VisionStatus.site_id == site_id))
