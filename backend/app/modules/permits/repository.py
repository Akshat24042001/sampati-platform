from __future__ import annotations

import uuid
from collections.abc import Sequence
from datetime import datetime

from sqlalchemy import ColumnElement, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.modules.permits.models import Permit


def _open(now: datetime) -> tuple[ColumnElement[bool], ColumnElement[bool]]:
    return Permit.closed_at.is_(None), Permit.valid_until > now


async def open_permits(session: AsyncSession, site_id: uuid.UUID, now: datetime) -> Sequence[Permit]:
    stmt = select(Permit).where(Permit.site_id == site_id, *_open(now)).order_by(Permit.valid_until)
    return (await session.scalars(stmt)).all()


async def ended_permits(
    session: AsyncSession, site_id: uuid.UUID, now: datetime, limit: int
) -> Sequence[Permit]:
    """Closed or past their end time, newest first."""
    ended = or_(Permit.closed_at.is_not(None), Permit.valid_until <= now)
    stmt = (
        select(Permit).where(Permit.site_id == site_id, ended).order_by(Permit.opened_at.desc()).limit(limit)
    )
    return (await session.scalars(stmt)).all()


async def open_for_zone(
    session: AsyncSession, site_id: uuid.UUID, zone_key: uuid.UUID, now: datetime
) -> Permit | None:
    stmt = select(Permit).where(Permit.site_id == site_id, Permit.zone_key == zone_key, *_open(now))
    return await session.scalar(stmt.limit(1))


async def get(session: AsyncSession, site_id: uuid.UUID, permit_id: uuid.UUID) -> Permit | None:
    return await session.scalar(select(Permit).where(Permit.site_id == site_id, Permit.id == permit_id))


async def add(session: AsyncSession, row: Permit) -> None:
    session.add(row)
    await session.flush()
