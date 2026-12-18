"""The audit service. Every data change in any module calls `record` inside its own transaction.

It only flushes. The caller commits, so the audit row and the change are saved or lost together.
"""

from __future__ import annotations

import uuid
from collections.abc import Sequence
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.core.paging import PageParams
from backend.app.modules.logs import repository
from backend.app.modules.logs.models import AuditLog


async def record(
    session: AsyncSession,
    *,
    action: str,
    entity_type: str,
    actor_label: str,
    actor_user_id: uuid.UUID | None = None,
    entity_id: str | None = None,
    old_value: dict[str, Any] | None = None,
    new_value: dict[str, Any] | None = None,
    source_ip: str | None = None,
    reason: str | None = None,
    site_id: uuid.UUID | None = None,
) -> AuditLog:
    """Add one audit row. Never pass passwords, tokens or camera addresses in the values."""
    entry = AuditLog(
        action=action,
        entity_type=entity_type,
        actor_label=actor_label[:200],
        actor_user_id=actor_user_id,
        entity_id=entity_id,
        old_value=old_value,
        new_value=new_value,
        source_ip=source_ip,
        reason=reason,
        site_id=site_id,
    )
    return await repository.add(session, entry)


async def list_entries(
    session: AsyncSession, params: PageParams, *, action: str | None = None, entity_type: str | None = None
) -> tuple[Sequence[AuditLog], int]:
    return await repository.list_entries(session, params, action=action, entity_type=entity_type)


async def has_idempotency_key(
    session: AsyncSession, *, action: str, entity_type: str, entity_id: str, idempotency_key: str
) -> bool:
    """Was this action already done for this entity with this key? The key is kept in `new_value`."""
    return await repository.has_key(
        session, action=action, entity_type=entity_type, entity_id=entity_id, idempotency_key=idempotency_key
    )
