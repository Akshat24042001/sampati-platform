"""Audit log database access. Insert and read only, there is no update or delete."""

from __future__ import annotations

from collections.abc import Sequence

from sqlalchemy import ColumnElement, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.core.paging import PageParams
from backend.app.modules.logs.models import AuditLog
from backend.app.modules.logs.schemas import AuditFilter

PROVIDER_PREFIX = "provider."
SETTING_ENTITY = "setting"


async def add(session: AsyncSession, entry: AuditLog) -> AuditLog:
    session.add(entry)
    await session.flush()
    return entry


def _conditions(wanted: AuditFilter) -> list[ColumnElement[bool]]:
    found: list[ColumnElement[bool]] = []
    if wanted.action:
        found.append(AuditLog.action == wanted.action)
    if wanted.entity_type:
        found.append(AuditLog.entity_type == wanted.entity_type)
    if wanted.actor_user_id:
        found.append(AuditLog.actor_user_id == wanted.actor_user_id)
    if wanted.date_from:
        found.append(AuditLog.created_at >= wanted.date_from)
    if wanted.date_to:
        found.append(AuditLog.created_at < wanted.date_to)
    if wanted.provider_only:
        found.append(AuditLog.action.startswith(PROVIDER_PREFIX))
    if wanted.client_settings is not None:
        found.append(~AuditLog.action.startswith(PROVIDER_PREFIX))
        found.append(
            or_(AuditLog.entity_type != SETTING_ENTITY, AuditLog.entity_id.in_(wanted.client_settings))
        )
    return found


async def list_entries(
    session: AsyncSession, params: PageParams, wanted: AuditFilter
) -> tuple[Sequence[AuditLog], int]:
    conditions = _conditions(wanted)
    query = select(AuditLog).where(*conditions)
    query = query.order_by(AuditLog.created_at.desc(), AuditLog.id).offset(params.offset).limit(params.limit)
    rows = (await session.scalars(query)).all()
    total = (await session.scalar(select(func.count()).select_from(AuditLog).where(*conditions))) or 0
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
