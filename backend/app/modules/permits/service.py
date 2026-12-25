"""Permits to work on a zone (D43). Every change writes an audit entry in the same transaction.

One open permit per zone. A permit ends when it is closed or when its end time passes. Rules with
`permit` set read the open ones through vision's setup reader; nothing here talks to vision.
"""

from __future__ import annotations

import uuid
from collections.abc import Sequence
from datetime import datetime, timedelta
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.core.errors import AppError, ConflictError, NotFoundError
from backend.app.core.security import utcnow
from backend.app.modules.logs import service as audit
from backend.app.modules.permits import repository
from backend.app.modules.permits.models import Permit
from backend.app.modules.permits.schemas import PermitIn, PermitOut, PermitStatus
from backend.app.modules.settings import service as settings_service
from backend.app.modules.zones import service as zones

ENTITY = "permit"
MAX_HOURS_KEY = "permits.max_hours"
RECENT_ENDED = 50  # ended permits shown under the open ones
REFUSED = 422
NO_ZONE = "That zone was not found."
NO_PERMIT = "That permit was not found."
ALREADY_OPEN = "This zone already has an open permit. Close it before opening a new one."
ALREADY_ENDED = "This permit has already ended."
PAST_END = "The end time must be later than now."


def status_of(row: Permit, now: datetime) -> PermitStatus:
    if row.closed_at is not None:
        return "closed"
    return "open" if now < row.valid_until else "expired"


async def permit_out(session: AsyncSession, row: Permit, now: datetime) -> PermitOut:
    return PermitOut(
        id=row.id,
        zone_key=row.zone_key,
        zone_name=await zones.name_of(session, row.zone_key),
        work=row.work,
        issued_by=row.issued_by,
        opened_at=row.opened_at,
        valid_until=row.valid_until,
        closed_at=row.closed_at,
        closed_by=row.closed_by,
        close_note=row.close_note,
        status=status_of(row, now),
    )


async def list_permits(
    session: AsyncSession, site_id: uuid.UUID, now: datetime, *, open_only: bool = False
) -> Sequence[Permit]:
    """Open permits first (ending soonest first), then the most recent ended ones."""
    found = list(await repository.open_permits(session, site_id, now))
    if not open_only:
        found += await repository.ended_permits(session, site_id, now, RECENT_ENDED)
    return found


def _value(row: Permit) -> dict[str, Any]:
    return {
        "zone_key": str(row.zone_key),
        "work": row.work,
        "valid_until": row.valid_until.isoformat(),
        "closed_at": None if row.closed_at is None else row.closed_at.isoformat(),
        "close_note": row.close_note,
    }


async def open_permit(
    session: AsyncSession,
    site_id: uuid.UUID,
    body: PermitIn,
    *,
    actor_label: str,
    actor_user_id: uuid.UUID | None = None,
) -> Permit:
    now = utcnow()
    if not await zones.exists(session, site_id, body.zone_key):
        raise NotFoundError(NO_ZONE)
    max_hours, _ = await settings_service.effective(session, site_id, MAX_HOURS_KEY)
    hours = float(max_hours or 0)
    if body.valid_until <= now:
        raise AppError(PAST_END, REFUSED)
    if body.valid_until > now + timedelta(hours=hours):
        raise AppError(f"A permit can be open for at most {hours:g} hours.", REFUSED)
    if await repository.open_for_zone(session, site_id, body.zone_key, now) is not None:
        raise ConflictError(ALREADY_OPEN)
    row = Permit(
        site_id=site_id,
        zone_key=body.zone_key,
        work=body.work,
        issued_by=actor_label,
        opened_at=now,
        valid_until=body.valid_until,
    )
    await repository.add(session, row)
    await audit.record(
        session,
        action="permit.open",
        entity_type=ENTITY,
        entity_id=str(row.id),
        actor_label=actor_label,
        actor_user_id=actor_user_id,
        site_id=site_id,
        new_value=_value(row),
    )
    return row


async def close_permit(
    session: AsyncSession,
    site_id: uuid.UUID,
    permit_id: uuid.UUID,
    note: str | None,
    *,
    actor_label: str,
    actor_user_id: uuid.UUID | None = None,
) -> Permit:
    now = utcnow()
    row = await repository.get(session, site_id, permit_id)
    if row is None:
        raise NotFoundError(NO_PERMIT)
    if status_of(row, now) != "open":
        raise ConflictError(ALREADY_ENDED)
    old = _value(row)
    row.closed_at, row.closed_by = now, actor_label
    row.close_note = (note or "").strip() or None
    await session.flush()
    await audit.record(
        session,
        action="permit.close",
        entity_type=ENTITY,
        entity_id=str(row.id),
        actor_label=actor_label,
        actor_user_id=actor_user_id,
        site_id=site_id,
        old_value=old,
        new_value=_value(row),
    )
    return row


async def open_zone_keys(session: AsyncSession, site_id: uuid.UUID, now: datetime) -> set[uuid.UUID]:
    """Zones with a permit open right now."""
    return {p.zone_key for p in await repository.open_permits(session, site_id, now)}
