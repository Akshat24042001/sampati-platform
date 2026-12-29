"""Managing people (A-08): list, add, set role, switch off or on, set a new password.

Guards: nobody changes their own role or switches themself off, only an Owner touches Owners,
and there is always one active Owner. Every change is audited, never with a password.
"""

from __future__ import annotations

import uuid
from collections.abc import Sequence

from fastapi import status
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.core import security
from backend.app.core.errors import AppError, ConflictError, NotFoundError
from backend.app.modules.access import repository, service
from backend.app.modules.access.models import User
from backend.app.modules.access.permissions import OWNER, PROVIDER
from backend.app.modules.access.principal import Principal
from backend.app.modules.access.service import USER_ENTITY
from backend.app.modules.features import service as features
from backend.app.modules.logs import service as audit

NO_USER = "That person was not found."
ONLY_OWNER = "Only an Owner can add or change an Owner."
OWN_ROLE = "You cannot change your own role."
OWN_OFF = "You cannot switch yourself off."
LAST_OWNER = "There must always be one Owner."
USER_LIMIT = "All the logins in your plan are in use. Contact Aivaura to add more."


def _guard_owner(actor: Principal, *roles: str) -> None:
    if OWNER in roles and not actor.is_owner:
        raise AppError(ONLY_OWNER, status.HTTP_403_FORBIDDEN)


async def _get(session: AsyncSession, user_id: uuid.UUID) -> User:
    user = await repository.get_user(session, user_id)
    if user is None or user.role.name == PROVIDER:
        raise NotFoundError(NO_USER)
    return user


async def list_users(session: AsyncSession) -> Sequence[User]:
    return [u for u in await repository.list_users(session) if u.role.name != PROVIDER]


async def active_count(session: AsyncSession) -> int:
    return sum(u.is_active for u in await list_users(session))


async def _check_room(session: AsyncSession) -> None:
    limit = (await features.current(session)).limits.users
    if limit is not None and await active_count(session) >= limit:
        raise ConflictError(USER_LIMIT)


async def add_user(session: AsyncSession, actor: Principal, username: str, password: str, role: str) -> User:
    _guard_owner(actor, role)
    await _check_room(session)
    return await service.create_user(
        session, username, password, role, actor_label=actor.username, actor_user_id=actor.user_id
    )


async def change_user(
    session: AsyncSession,
    actor: Principal,
    user_id: uuid.UUID,
    *,
    role: str | None = None,
    is_active: bool | None = None,
) -> User:
    owners = await repository.lock_active_owner_ids(session, OWNER)
    user = await _get(session, user_id)
    old_role, old_active = user.role.name, user.is_active
    new_role = old_role if role is None else role
    new_active = old_active if is_active is None else is_active
    if (new_role, new_active) == (old_role, old_active):
        return user
    _guard_owner(actor, old_role, new_role)
    if user.id == actor.user_id:
        raise ConflictError(OWN_ROLE if new_role != old_role else OWN_OFF)
    if owners == {user.id} and (new_role != OWNER or not new_active):
        raise ConflictError(LAST_OWNER)
    if new_active and not old_active:
        await _check_room(session)
    if new_role != old_role:
        found = await repository.get_role_by_name(session, new_role)
        if found is None:
            raise AppError("Unknown role.")
        user.role = found
    user.is_active = new_active
    if not new_active:
        await repository.revoke_all_for_user(session, user.id, security.utcnow())
    await session.flush()
    await audit.record(
        session,
        action="user.update",
        entity_type=USER_ENTITY,
        entity_id=str(user.id),
        actor_user_id=actor.user_id,
        actor_label=actor.username,
        old_value={"username": user.username, "role": old_role, "active": old_active},
        new_value={"username": user.username, "role": new_role, "active": new_active},
    )
    return user


async def reset_password(session: AsyncSession, actor: Principal, user_id: uuid.UUID, password: str) -> None:
    """Sets the password, lifts any lockout and signs the person out everywhere."""
    user = await _get(session, user_id)
    _guard_owner(actor, user.role.name)
    service.check_password(password)
    user.password_hash = security.hash_password(password)
    user.failed_attempts = 0
    user.locked_until = None
    await repository.revoke_all_for_user(session, user.id, security.utcnow())
    await audit.record(
        session,
        action="user.password_reset",
        entity_type=USER_ENTITY,
        entity_id=str(user.id),
        actor_user_id=actor.user_id,
        actor_label=actor.username,
        new_value={"username": user.username},
    )
