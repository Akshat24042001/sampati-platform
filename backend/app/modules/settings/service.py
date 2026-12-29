"""Effective values (rule > zone > camera > site > default) and checked changes with audit.

Draft-kind values are applied directly in Phase 2. Draft and publish for them comes with P4-05.
"""

from __future__ import annotations

import uuid
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from fastapi import status
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.core import registry
from backend.app.core.errors import AppError, NotFoundError
from backend.app.core.setting_def import LEVELS_STRONGEST_FIRST, Level, SettingDef, Value
from backend.app.modules.cameras import service as cameras
from backend.app.modules.features import accounts
from backend.app.modules.logs import service as audit
from backend.app.modules.rules import service as rules
from backend.app.modules.settings import repository
from backend.app.modules.settings.models import SettingValue
from backend.app.modules.zones import service as zones

UNPROCESSABLE = status.HTTP_422_UNPROCESSABLE_CONTENT
SETTING_ENTITY = "setting"
NO_SITE_MESSAGE = "No site has been set up yet."
OWNER_ONLY_MESSAGE = "Only the Owner can change this value."
WHATSAPP_KEY = "alert.whatsapp_enabled"
WHATSAPP_MESSAGE = "WhatsApp is not set up yet. Contact Aivaura."
REASON_MESSAGE = "This is a risky value. Please give a reason."


@dataclass(frozen=True)
class Actor:
    """Who is changing a value. Built by the router from the logged-in user."""

    user_id: uuid.UUID
    label: str
    is_owner: bool


@dataclass(frozen=True)
class Scope:
    camera_id: uuid.UUID | None = None
    zone_id: uuid.UUID | None = None
    rule_id: uuid.UUID | None = None

    def targets(self) -> list[tuple[Level, uuid.UUID | None]]:
        found: list[tuple[Level, uuid.UUID | None]] = [("site", None)]
        for level, target in (("camera", self.camera_id), ("zone", self.zone_id), ("rule", self.rule_id)):
            if target is not None:
                found.append((level, target))  # type: ignore[arg-type]
        return found


def _pick(defn: SettingDef, rows: Sequence[SettingValue]) -> tuple[Value | None, str]:
    by_level = {r.level: r for r in rows if r.key == defn.key}
    for level in LEVELS_STRONGEST_FIRST:
        if level in by_level:
            value: Value = by_level[level].value
            return value, level
    return defn.default, "default"


def _definition(key: str) -> SettingDef:
    defn = registry.get(key)
    if defn is None:
        raise NotFoundError("Unknown setting.")
    return defn


async def require_site(session: AsyncSession) -> uuid.UUID:
    site_id = await repository.first_site_id(session)
    if site_id is None:
        raise NotFoundError(NO_SITE_MESSAGE)
    return site_id


async def effective(
    session: AsyncSession,
    site_id: uuid.UUID,
    key: str,
    camera_id: uuid.UUID | None = None,
    zone_id: uuid.UUID | None = None,
    rule_id: uuid.UUID | None = None,
) -> tuple[Value | None, str]:
    """The value that applies, and where it comes from: rule, zone, camera, site or default."""
    defn = _definition(key)
    scope = Scope(camera_id, zone_id, rule_id)
    rows = await repository.find_values(session, site_id, [key], scope.targets())
    return _pick(defn, rows)


async def effective_all(
    session: AsyncSession, site_id: uuid.UUID, scope: Scope
) -> list[tuple[SettingDef, Value | None, str]]:
    rows = await repository.find_values(session, site_id, list(registry.REGISTRY), scope.targets())
    return [(d, *_pick(d, rows)) for d in registry.REGISTRY.values()]


async def site_value(session: AsyncSession, key: str) -> Value:
    """Site-level value for code that has no site in hand (login limits). Default if no site yet."""
    site_id = await repository.first_site_id(session)
    value = registry.default_of(key) if site_id is None else (await effective(session, site_id, key))[0]
    assert value is not None
    return value


async def changed_at(session: AsyncSession, site_id: uuid.UUID, key: str) -> datetime | None:
    """When a person last set this value for the site. None when it is still the default."""
    row = await repository.get_exact(session, site_id, key, "site", None)
    return row.updated_at if row else None


async def _check_target(
    session: AsyncSession, site_id: uuid.UUID, level: Level, target_id: uuid.UUID | None
) -> None:
    if level == "site":
        if target_id is not None:
            raise AppError("A site value does not take a target.", UNPROCESSABLE)
        return
    if target_id is None:
        raise AppError(f"A {level} value needs a {level} id.", UNPROCESSABLE)
    checks = {"camera": cameras.exists, "zone": zones.exists, "rule": rules.rule_exists}
    if not await checks[level](session, site_id, target_id):
        raise NotFoundError(f"That {level} was not found.")


def _prepare(defn: SettingDef, actor: Actor, level: Level, reason: str | None) -> str | None:
    if level not in defn.levels:
        allowed = ", ".join(defn.levels)
        raise AppError(f"This value cannot be set at {level} level. Allowed: {allowed}.", UNPROCESSABLE)
    if defn.permission == "owner" and not actor.is_owner:
        raise AppError(OWNER_ONLY_MESSAGE, status.HTTP_403_FORBIDDEN)
    cleaned = (reason or "").strip() or None
    if defn.risky and cleaned is None:
        raise AppError(REASON_MESSAGE, UNPROCESSABLE)
    return cleaned


def _entry(level: Level, target_id: uuid.UUID | None, value: Any) -> dict[str, Any]:
    return {"level": level, "target_id": str(target_id) if target_id else None, "value": value}


async def set_value(
    session: AsyncSession,
    actor: Actor,
    key: str,
    level: Level,
    target_id: uuid.UUID | None,
    value: object,
    reason: str | None,
) -> None:
    defn = _definition(key)
    reason = _prepare(defn, actor, level, reason)
    try:
        clean = registry.check_value(defn, value)
    except ValueError as exc:
        raise AppError(str(exc), UNPROCESSABLE) from exc
    if key == WHATSAPP_KEY and clean is True and (await accounts.settings_now(session)).whatsapp_missing():
        raise AppError(WHATSAPP_MESSAGE, status.HTTP_409_CONFLICT)
    site_id = await require_site(session)
    await _check_target(session, site_id, level, target_id)
    row = await repository.get_exact(session, site_id, key, level, target_id)
    old = _entry(level, target_id, row.value) if row else None
    if row is None:
        await repository.add(
            session,
            SettingValue(
                site_id=site_id,
                key=key,
                level=level,
                target_id=target_id,
                value=clean,
                updated_by=actor.label,
            ),
        )
    else:
        row.value = clean
        row.updated_by = actor.label
    await audit.record(
        session,
        action="setting.set",
        entity_type=SETTING_ENTITY,
        entity_id=key,
        actor_user_id=actor.user_id,
        actor_label=actor.label,
        site_id=site_id,
        old_value=old,
        new_value=_entry(level, target_id, clean),
        reason=reason,
    )


async def reset_value(
    session: AsyncSession,
    actor: Actor,
    key: str,
    level: Level,
    target_id: uuid.UUID | None,
    reason: str | None,
) -> None:
    defn = _definition(key)
    reason = _prepare(defn, actor, level, reason)
    site_id = await require_site(session)
    row = await repository.get_exact(session, site_id, key, level, target_id)
    if row is None:
        raise NotFoundError("Nothing is set at that level.")
    old = _entry(level, target_id, row.value)
    await repository.remove(session, row)
    await audit.record(
        session,
        action="setting.reset",
        entity_type=SETTING_ENTITY,
        entity_id=key,
        actor_user_id=actor.user_id,
        actor_label=actor.label,
        site_id=site_id,
        old_value=old,
        reason=reason,
    )
