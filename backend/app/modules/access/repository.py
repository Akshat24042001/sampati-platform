from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.modules.access.models import AuthSession, Role, User


async def get_user_by_username(session: AsyncSession, username: str) -> User | None:
    """Lock the row until commit, so parallel wrong passwords are counted one by one."""
    return await session.scalar(select(User).where(User.username == username).with_for_update(of=User))


async def get_user(session: AsyncSession, user_id: uuid.UUID) -> User | None:
    return await session.scalar(select(User).where(User.id == user_id))


async def get_role_by_name(session: AsyncSession, name: str) -> Role | None:
    return await session.scalar(select(Role).where(Role.name == name))


async def add_user(session: AsyncSession, user: User) -> User:
    session.add(user)
    await session.flush()
    return user


async def add_session(session: AsyncSession, row: AuthSession) -> AuthSession:
    session.add(row)
    await session.flush()
    return row


async def get_session_by_hash(session: AsyncSession, refresh_hash: str) -> AuthSession | None:
    return await session.scalar(select(AuthSession).where(AuthSession.refresh_hash == refresh_hash))


async def get_session_by_id(session: AsyncSession, session_id: uuid.UUID) -> AuthSession | None:
    return await session.scalar(select(AuthSession).where(AuthSession.id == session_id))


async def revoke_all_for_user(session: AsyncSession, user_id: uuid.UUID, now: datetime) -> None:
    await session.execute(
        update(AuthSession)
        .where(AuthSession.user_id == user_id, AuthSession.revoked_at.is_(None))
        .values(revoked_at=now)
    )
