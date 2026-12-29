"""Aivaura's login and what it can change (D68): the signed feature list and the account details."""

from __future__ import annotations

import secrets
import uuid
from datetime import datetime, timedelta
from typing import Any

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.core import security
from backend.app.core.errors import AppError, ConflictError, NotFoundError
from backend.app.core.site_models import Site
from backend.app.modules.access import repository as people
from backend.app.modules.access import service as access
from backend.app.modules.access.models import User
from backend.app.modules.access.permissions import PROVIDER
from backend.app.modules.access.principal import Principal
from backend.app.modules.access.service import AuthError, LockedError, LoginResult
from backend.app.modules.features import accounts, catalog, signing
from backend.app.modules.features import service as features
from backend.app.modules.features.catalog import Limits, SiteFeatures
from backend.app.modules.features.models import ProviderAccount, SiteFeatureSet
from backend.app.modules.logs import service as audit
from backend.app.modules.provider import totp
from backend.app.modules.use_cases import service as use_cases
from contracts.secret_store import SecretStoreError, decrypt_bytes, encrypt_bytes

# Fixed on purpose, not settings: a client could loosen a setting.
MAX_WRONG = 5
LOCK_MINUTES = 15
MIN_PASSWORD = 14
RECOVERY_GROUPS = 4
RECOVERY_GROUP_LENGTH = 5
RECOVERY_LETTERS = "ABCDEFGHJKMNPQRSTUVWXYZ23456789"  # nothing that looks like another letter
ENTITY = "provider"
Values = dict[str, Any] | None
WRONG = "Wrong sign in details."
WRONG_PASSWORD = "That password is not right."
EXISTS = "There is already an Aivaura login on this PC."
SHORT = f"The password must be at least {MIN_PASSWORD} characters."
CUSTOM = "custom"


def _new_recovery() -> str:
    size = RECOVERY_GROUP_LENGTH
    letters = [secrets.choice(RECOVERY_LETTERS) for _ in range(RECOVERY_GROUPS * size)]
    return "-".join("".join(letters[i : i + size]) for i in range(0, len(letters), size))


def _check_length(password: str) -> None:
    if len(password) < MIN_PASSWORD:
        raise AppError(SHORT)


async def _log(
    session: AsyncSession, user: User, action: str, *, old: Values = None, new: Values = None
) -> None:
    await audit.record(
        session,
        action=action,
        entity_type=ENTITY,
        entity_id=str(user.id),
        actor_user_id=user.id,
        actor_label=user.username,
        old_value=old,
        new_value=new,
    )


async def _add_list(
    session: AsyncSession,
    user: User,
    key: Ed25519PrivateKey,
    wanted: SiteFeatures,
) -> int:
    number = await features.last_number(session) + 1
    site_id = await session.scalar(select(Site.id).order_by(Site.created_at, Site.id).limit(1))
    body = features.body_of(site_id, number, wanted)
    session.add(
        SiteFeatureSet(number=number, body=body, signature=signing.sign(key, body), created_by=user.username)
    )
    await session.flush()
    return number


async def set_up(session: AsyncSession, username: str, password: str, *, keep_all: bool) -> tuple[str, str]:
    """Make the one Aivaura login. Returns the phone secret and the recovery code, both shown once.
    `keep_all` is for a site already in use: its people keep what they have until the list is changed."""
    if await features.is_managed(session):
        raise ConflictError(EXISTS)
    _check_length(password)
    user = await access.create_user(session, username, password, PROVIDER, actor_label="setup")
    secret, recovery, salt = totp.new_secret(), _new_recovery(), signing.new_salt()
    key = signing.private_key(password, salt)
    session.add(
        ProviderAccount(
            user_id=user.id,
            public_key=signing.public_text(key),
            key_salt=salt,
            totp_secret=encrypt_bytes(secret.encode()),
            recovery_hash=security.hash_password(recovery),
        )
    )
    await session.flush()
    if keep_all:
        levels: dict[str, catalog.Level] = {**catalog.UNMANAGED.levels, "ai_look": "off"}
        await _add_list(session, user, key, SiteFeatures(levels, plan=CUSTOM))
    else:
        start = catalog.START_PLAN
        first = SiteFeatures(dict(catalog.PLANS[start]), plan=start, use_cases={})
        await _add_list(session, user, key, first)
    await _log(session, user, "provider.setup")
    return secret, recovery


async def _load(session: AsyncSession, user_id: uuid.UUID) -> tuple[User, ProviderAccount]:
    account = await session.get(ProviderAccount, user_id, with_for_update=True)
    user = await people.get_user(session, user_id)
    if account is None or user is None:
        raise NotFoundError("Not found.")
    return user, account


async def _wrong(session: AsyncSession, user: User, now: datetime, ip: str | None, message: str) -> None:
    user.failed_attempts += 1
    if user.failed_attempts >= MAX_WRONG:
        user.failed_attempts = 0
        user.locked_until = now + timedelta(minutes=LOCK_MINUTES)
        await people.revoke_all_for_user(session, user.id, now)
    await audit.record(
        session,
        action="auth.login_failed",
        entity_type="user",
        entity_id=str(user.id),
        actor_user_id=user.id,
        actor_label=user.username,
        source_ip=ip,
        reason="wrong details" if user.locked_until is None else "wrong details, locked",
    )
    await session.commit()
    raise AuthError(message)


def _code_fits(account: ProviderAccount, code: str, now: datetime) -> bool:
    """A phone code newer than the last one used, or the recovery code, which then stops working."""
    code = code.strip().upper()
    if code.isdigit():
        try:
            secret = decrypt_bytes(account.totp_secret).decode()
        except SecretStoreError:
            return False
        step = totp.matching_step(secret, code, now.timestamp(), account.last_step)
        if step is not None:
            account.last_step = step
        return step is not None
    if account.recovery_hash and security.verify_password(account.recovery_hash, code):
        account.recovery_hash = None
        return True
    return False


async def login(
    session: AsyncSession,
    username: str,
    password: str,
    code: str,
    ip: str | None,
    now: datetime | None = None,
) -> LoginResult:
    now = now or security.utcnow()
    user = await people.get_user_by_username(session, username.strip().lower())
    account = await session.get(ProviderAccount, user.id, with_for_update=True) if user else None
    if user is None or account is None or user.role.name != PROVIDER or not user.is_active:
        security.verify_password(security.dummy_hash(), password)
        raise AuthError(WRONG)
    if user.locked_until is not None and user.locked_until > now:
        raise LockedError(access.LOCKED_MESSAGE)
    user.locked_until = None
    right = security.verify_password(user.password_hash, password)
    if not right or not _code_fits(account, code, now):
        await _wrong(session, user, now, ip, WRONG)
    user.failed_attempts = 0
    user.last_login_at = now
    result = await access.start_session(session, user, ip, now)
    await audit.record(
        session,
        action="auth.login",
        entity_type="session",
        entity_id=str(result.principal.session_id),
        actor_user_id=user.id,
        actor_label=user.username,
        source_ip=ip,
    )
    return result


async def _confirmed(session: AsyncSession, who: Principal, password: str) -> tuple[User, ProviderAccount]:
    """The password again. Wrong ones count toward the same lock as the sign in."""
    user, account = await _load(session, who.user_id)
    if not security.verify_password(user.password_hash, password):
        # 422 and not 401: the screen would take a 401 for an ended session.
        try:
            await _wrong(session, user, security.utcnow(), None, WRONG_PASSWORD)
        except AuthError as exc:
            raise AppError(exc.message, 422) from exc
    user.failed_attempts = 0
    return user, account


def _plan_name(plan: str, levels: dict[str, catalog.Level]) -> str:
    return plan if catalog.PLANS.get(plan) == levels else CUSTOM


async def save_features(
    session: AsyncSession,
    who: Principal,
    password: str,
    plan: str,
    levels: dict[str, str],
    limits: Limits,
    sold: dict[uuid.UUID, int | None] | None = None,
    hidden_tabs: list[str] | None = None,
) -> int:
    """`sold` (use case id -> number of cameras) and `hidden_tabs`: None keeps what the site has."""
    user, account = await _confirmed(session, who, password)
    old = await features.granted(session)
    clean = catalog.clean_levels(levels)
    name = _plan_name(plan, clean)
    key = signing.private_key(password, account.key_salt)
    given = old.use_cases if sold is None else await use_cases.grants_for(session, sold, clean)
    tabs = old.hidden_tabs if hidden_tabs is None else frozenset(hidden_tabs) & frozenset(catalog.TABS)
    wanted = SiteFeatures(clean, limits, name, use_cases=given, hidden_tabs=tabs)
    number = await _add_list(session, user, key, wanted)
    changed = {k: v for k, v in clean.items() if old.levels.get(k) != v}
    await _log(
        session,
        user,
        "provider.features",
        old={"plan": old.plan, **{k: old.levels.get(k) for k in changed}, **_sold_text(old)},
        new={"plan": name, "number": number, **changed, "limits": _limits_text(limits), **_sold_text(wanted)},
    )
    return number


def _sold_text(site: SiteFeatures) -> dict[str, Any]:
    sold = None if site.use_cases is None else {key: g.cameras for key, g in site.use_cases.items()}
    return {"use_cases": sold, "hidden_tabs": sorted(site.hidden_tabs)}


def _limits_text(limits: Limits) -> dict[str, str | int | None]:
    end = limits.end_date.isoformat() if limits.end_date else None
    return {"cameras": limits.cameras, "users": limits.users, "end_date": end}


async def put_secret(session: AsyncSession, who: Principal, name: str, value: str) -> None:
    user, _ = await _load(session, who.user_id)
    await accounts.put(session, name, value, user.username)
    await _log(session, user, "provider.account", new={"name": name, "set": bool(value.strip())})


async def new_codes(session: AsyncSession, who: Principal, password: str) -> tuple[str, str, str]:
    """A new phone secret and recovery code. The old ones stop at once. Third is the username."""
    user, account = await _confirmed(session, who, password)
    secret, recovery = totp.new_secret(), _new_recovery()
    account.totp_secret = encrypt_bytes(secret.encode())
    account.recovery_hash, account.last_step = security.hash_password(recovery), 0
    await _log(session, user, "provider.codes")
    return secret, recovery, user.username


async def _set_password(session: AsyncSession, user: User, account: ProviderAccount, password: str) -> None:
    """A new password means a new signing key, so the list in force is signed again with it."""
    _check_length(password)
    now = await features.granted(session)
    user.password_hash = security.hash_password(password)
    account.key_salt = signing.new_salt()
    key = signing.private_key(password, account.key_salt)
    account.public_key = signing.public_text(key)
    await session.flush()
    await _add_list(session, user, key, now)
    await people.revoke_all_for_user(session, user.id, security.utcnow())


async def change_password(session: AsyncSession, who: Principal, password: str, new_password: str) -> None:
    user, account = await _confirmed(session, who, password)
    await _set_password(session, user, account, new_password)
    await _log(session, user, "provider.password")


async def reset(session: AsyncSession, recovery: str, new_password: str) -> tuple[str, str, str]:
    """For a lost password or phone, run on the PC itself. Needs the recovery code, which is used up."""
    account = await features.account(session)
    if account is None or not account.recovery_hash:
        raise NotFoundError("There is no Aivaura login with a recovery code on this PC.")
    if not security.verify_password(account.recovery_hash, recovery.strip().upper()):
        raise AppError("That recovery code is not right.")
    user, account = await _load(session, account.user_id)
    await _set_password(session, user, account, new_password)
    secret, new_recovery = totp.new_secret(), _new_recovery()
    account.totp_secret, account.last_step = encrypt_bytes(secret.encode()), 0
    account.recovery_hash = security.hash_password(new_recovery)
    user.failed_attempts, user.locked_until = 0, None
    await _log(session, user, "provider.reset")
    return secret, new_recovery, user.username
