"""Audit log database access. Insert and read only, there is no update or delete."""

from __future__ import annotations

from collections.abc import Sequence

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.core.paging import PageParams
from backend.app.modules.logs.models import AuditLog


async def add(session: AsyncSession, entry: AuditLog) -> AuditLog:
    session.add(entry)
    await session.flush()
    return entry


async def list_entries(
    session: AsyncSession, params: PageParams, *, action: str | None, entity_type: str | None
) -> tuple[Sequence[AuditLog], int]:
    query = select(AuditLog)
    count = select(func.count()).select_from(AuditLog)
    if action:
        query, count = query.where(AuditLog.action == action), count.where(AuditLog.action == action)
    if entity_type:
        query = query.where(AuditLog.entity_type == entity_type)
        count = count.where(AuditLog.entity_type == entity_type)
    query = query.order_by(AuditLog.created_at.desc(), AuditLog.id).offset(params.offset).limit(params.limit)
    rows = (await session.scalars(query)).all()
    total = (await session.scalar(count)) or 0
    return rows, total


async def has_key(
    session: AsyncSession, *, action: str, entity_type: str, entity_id: str, idempotency_key: str
) -> bool:
    """True when an entry for this action on this entity was saved with this idempotency key."""
    query = (
        select(AuditLog.id)
        .where(
            AuditLog.action == action,
            AuditLog.entity_type == entity_type,
            AuditLog.entity_id == entity_id,
            AuditLog.new_value["idempotency_key"].as_string() == idempotency_key,
        )
        .limit(1)
    )
    return (await session.scalar(query)) is not None
