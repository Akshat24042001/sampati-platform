from __future__ import annotations

import uuid
from collections.abc import Sequence

from sqlalchemy import ColumnElement, and_, delete, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.core.setting_def import Level
from backend.app.core.site_models import Site
from backend.app.modules.settings.models import SettingValue


def _target_match(level: Level, target_id: uuid.UUID | None) -> ColumnElement[bool]:
    column = SettingValue.target_id
    return and_(SettingValue.level == level, column.is_(None) if target_id is None else column == target_id)


async def first_site_id(session: AsyncSession) -> uuid.UUID | None:
    """One site per box today (blueprint 6.1), so the oldest site is the site."""
    return await session.scalar(select(Site.id).order_by(Site.created_at, Site.id).limit(1))


async def find_values(
    session: AsyncSession,
    site_id: uuid.UUID,
    keys: Sequence[str],
    targets: Sequence[tuple[Level, uuid.UUID | None]],
) -> Sequence[SettingValue]:
    stmt = select(SettingValue).where(
        SettingValue.site_id == site_id,
        SettingValue.key.in_(keys),
        or_(*(_target_match(level, target) for level, target in targets)),
    )
    return (await session.scalars(stmt)).all()


async def get_exact(
    session: AsyncSession, site_id: uuid.UUID, key: str, level: Level, target_id: uuid.UUID | None
) -> SettingValue | None:
    rows = await find_values(session, site_id, [key], [(level, target_id)])
    return rows[0] if rows else None


async def add(session: AsyncSession, row: SettingValue) -> SettingValue:
    session.add(row)
    await session.flush()
    return row


async def remove(session: AsyncSession, row: SettingValue) -> None:
    await session.execute(delete(SettingValue).where(SettingValue.id == row.id))
