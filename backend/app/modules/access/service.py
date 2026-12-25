"""Login, refresh, logout, user creation. Failed logins are audited (never with the password).

Failure paths commit their own audit row before raising, because the request transaction
is rolled back when an error leaves the handler.
"""

from __future__ import annotations

import logging
import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta

from fastapi import status
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.core import security
from backend.app.core.errors import AppError, ConflictError
from backend.app.modules.access import repository
from backend.app.modules.access.models import AuthSession, User
from backend.app.modules.logs import service as audit
from backend.app.modules.settings import service as settings_service

logger = logging.getLogger(__name__)

WRONG_LOGIN_MESSAGE = "Wrong username or password."
LOCKED_MESSAGE = "Too many wrong attempts. Try again later."
SESSION_ENDED_MESSAGE = "Your session has ended. Please log in again."
USER_ENTITY = "user"
SESSION_ENTITY = "session"


class AuthError(AppError):
    status_code = status.HTTP_401_UNAUTHORIZED


class LockedError(AppError):
    status_code = status.HTTP_429_TOO_MANY_REQUESTS


@dataclass(frozen=True)
class Principal:
    user_id: uuid.UUID
    session_id: uuid.UUID
    username: str
    role: str
    permissions: frozenset[str]


@dataclass(frozen=True)
class LoginResult:
    principal: Principal
    access_token: str
    refresh_token: str
    access_seconds: int
    refresh_seconds: int


def _principal(user: User, session_id: uuid.UUID) -> Principal:
    perms = frozenset(p.permission for p in user.role.permissions)
    return Principal(user.id, session_id, user.username, user.role.name, perms)


async def _start_session(
    session: AsyncSession, user: User, source_ip: str | None, now: datetime
) -> LoginResult:
    token, token_hash = security.new_refresh_token()
    access_minutes = int(await settings_service.site_value(session, "access.token_minutes"))
    refresh_days = int(await settings_service.site_value(session, "access.refresh_days"))
    row = await repository.add_session(
        session,
        AuthSession(
            user_id=user.id,
            refresh_hash=token_hash,
            expires_at=now + timedelta(days=refresh_days),
            source_ip=source_ip,
        ),
    )
    access = security.create_access_token(user.id, row.id, access_minutes, now)
    return LoginResult(_principal(user, row.id), access, token, access_minutes * 60, refresh_days * 86400)


async def _fail_login(
    session: AsyncSession, username: str, source_ip: str | None, reason: str, user: User | None
) -> None:
    await audit.record(
        session,
        action="auth.login_failed",
        entity_type=USER_ENTITY,
        entity_id=str(user.id) if user else None,
        actor_user_id=user.id if user else None,
        actor_label=username,
        source_ip=source_ip,
        reason=reason,
    )
    await session.commit()


async def login(
    session: AsyncSession, username: str, password: str, source_ip: str | None, now: datetime | None = None
) -> LoginResult:
    now = now or security.utcnow()
    username = username.strip().lower()
    user = await repository.get_user_by_username(session, username)
    if user is None or not user.is_active:
        security.verify_password(security.dummy_hash(), password)
        await _fail_login(session, username, source_ip, "unknown or inactive user", user)
        raise AuthError(WRONG_LOGIN_MESSAGE)
    if user.locked_until is not None and user.locked_until > now:
        await _fail_login(session, username, source_ip, "account locked", user)
        raise LockedError(LOCKED_MESSAGE)
    if not security.verify_password(user.password_hash, password):
        user.failed_attempts += 1
        reason = "wrong password"
        max_attempts = int(await settings_service.site_value(session, "access.lockout_attempts"))
        if user.failed_attempts >= max_attempts:
            lock_minutes = int(await settings_service.site_value(session, "access.lockout_minutes"))
            user.locked_until = now + timedelta(minutes=lock_minutes)
            user.failed_attempts = 0
            reason = "wrong password, account locked"
        await _fail_login(session, username, source_ip, reason, user)
        raise AuthError(WRONG_LOGIN_MESSAGE)
    user.failed_attempts = 0
    user.locked_until = None
    user.last_login_at = now
    result = await _start_session(session, user, source_ip, now)
    await audit.record(
        session,
        action="auth.login",
        entity_type=SESSION_ENTITY,
        entity_id=str(result.principal.session_id),
        actor_user_id=user.id,
        actor_label=user.username,
        source_ip=source_ip,
    )
    return result


async def refresh(
    session: AsyncSession, token: str | None, source_ip: str | None, now: datetime | None = None
) -> LoginResult:
    now = now or security.utcnow()
    row = await repository.get_session_by_hash(session, security.hash_refresh_token(token)) if token else None
    if row is None:
        raise AuthError(SESSION_ENDED_MESSAGE)
    user = await repository.get_user(session, row.user_id)
    if row.revoked_at is not None:
        # An old token was used again: treat as stolen and end every session of this user.
        await repository.revoke_all_for_user(session, row.user_id, now)
        await audit.record(
            session,
            action="auth.refresh_reuse",
            entity_type=SESSION_ENTITY,
            entity_id=str(row.id),
            actor_user_id=row.user_id,
            actor_label=user.username if user else "unknown",
            source_ip=source_ip,
            reason="revoked refresh token used again, all sessions ended",
        )
        await session.commit()
        raise AuthError(SESSION_ENDED_MESSAGE)
    if row.expires_at <= now or user is None or not user.is_active:
        raise AuthError(SESSION_ENDED_MESSAGE)
    row.revoked_at = now
    result = await _start_session(session, user, source_ip, now)
    for action, session_id in (
        ("auth.session_revoke", row.id),
        ("auth.session_create", result.principal.session_id),
    ):
        await audit.record(
            session,
            action=action,
            entity_type=SESSION_ENTITY,
            entity_id=str(session_id),
            actor_user_id=user.id,
            actor_label=user.username,
            source_ip=source_ip,
            reason="refresh",
        )
    return result


async def logout(session: AsyncSession, token: str | None, source_ip: str | None) -> None:
    row = await repository.get_session_by_hash(session, security.hash_refresh_token(token)) if token else None
    if row is None or row.revoked_at is not None:
        return
    row.revoked_at = security.utcnow()
    user = await repository.get_user(session, row.user_id)
    await audit.record(
        session,
        action="auth.logout",
        entity_type=SESSION_ENTITY,
        entity_id=str(row.id),
        actor_user_id=row.user_id,
        actor_label=user.username if user else "unknown",
        source_ip=source_ip,
    )


async def authenticate(session: AsyncSession, access_token: str) -> Principal:
    """Check an access token and that its session is still live. Role changes apply at once."""
    try:
        claims = security.decode_access_token(access_token)
    except security.TokenError as exc:
        raise AuthError(SESSION_ENDED_MESSAGE) from exc
    row = await repository.get_session_by_id(session, claims.session_id)
    user = await repository.get_user(session, claims.user_id)
    if row is None or row.revoked_at is not None or user is None or not user.is_active:
        raise AuthError(SESSION_ENDED_MESSAGE)
    return _principal(user, row.id)


def check_password(password: str) -> None:
    if len(password) < security.MIN_PASSWORD_LENGTH:
        raise AppError(f"Password must be at least {security.MIN_PASSWORD_LENGTH} characters.")


async def any_user(session: AsyncSession) -> bool:
    """False on a brand new install, before the first Owner is made."""
    return bool(await repository.list_users(session))


async def create_user(
    session: AsyncSession,
    username: str,
    password: str,
    role_name: str,
    *,
    actor_label: str,
    actor_user_id: uuid.UUID | None = None,
) -> User:
    username = username.strip().lower()
    if not username:
        raise AppError("Username is required.")
    check_password(password)
    role = await repository.get_role_by_name(session, role_name)
    if role is None:
        raise AppError("Unknown role.")
    user = User(username=username, password_hash=security.hash_password(password), role_id=role.id)
    try:
        await repository.add_user(session, user)
    except IntegrityError as exc:
        raise ConflictError("That username is already taken.") from exc
    await session.refresh(user, ["role"])
    await audit.record(
        session,
        action="user.create",
        entity_type=USER_ENTITY,
        entity_id=str(user.id),
        actor_user_id=actor_user_id,
        actor_label=actor_label,
        new_value={"username": username, "role": role_name},
    )
    return user
