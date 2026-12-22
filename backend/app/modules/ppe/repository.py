from __future__ import annotations

import uuid
from collections.abc import Sequence

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.modules.ppe.models import PpeItem, PpeTest


async def items(session: AsyncSession, site_id: uuid.UUID) -> Sequence[PpeItem]:
    stmt = select(PpeItem).where(PpeItem.site_id == site_id).order_by(PpeItem.created_at, PpeItem.name)
    return (await session.scalars(stmt)).all()


async def item(session: AsyncSession, site_id: uuid.UUID, item_id: uuid.UUID) -> PpeItem | None:
    return await session.scalar(select(PpeItem).where(PpeItem.site_id == site_id, PpeItem.id == item_id))


async def add(session: AsyncSession, row: PpeItem | PpeTest) -> None:
    session.add(row)
    await session.flush()


async def test(session: AsyncSession, site_id: uuid.UUID, test_id: uuid.UUID) -> PpeTest | None:
    return await session.scalar(select(PpeTest).where(PpeTest.site_id == site_id, PpeTest.id == test_id))


async def names_of(session: AsyncSession, ids: Sequence[uuid.UUID]) -> list[str]:
    stmt = select(PpeItem.name).where(PpeItem.id.in_(ids)).order_by(PpeItem.name)
    return list((await session.scalars(stmt)).all())
