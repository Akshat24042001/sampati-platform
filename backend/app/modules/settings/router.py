"""Settings API, generated from the registry (blueprint 4.1)."""

from __future__ import annotations

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends
from fastapi.responses import JSONResponse
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.core import registry
from backend.app.core.deps import db_session
from backend.app.core.responses import Envelope, ok
from backend.app.core.setting_def import Level, SettingDef, Value
from backend.app.modules.access.deps import Principal, require_permission
from backend.app.modules.access.permissions import SETTINGS_EDIT, SETTINGS_VIEW
from backend.app.modules.settings import client, labels, service
from backend.app.modules.settings.schemas import EmptyOut, LanguageOut, SettingOut, SettingSet
from backend.app.modules.settings.service import Actor, Scope

router = APIRouter(prefix="/settings", tags=["settings"])

View = Annotated[Principal, Depends(require_permission(SETTINGS_VIEW))]
Edit = Annotated[Principal, Depends(require_permission(SETTINGS_EDIT))]
Db = Annotated[AsyncSession, Depends(db_session, scope="function")]


def _actor(principal: Principal) -> Actor:
    return Actor(principal.user_id, principal.username, principal.is_owner)


async def _language(session: AsyncSession) -> str:
    return str(await service.site_value(session, "look.language"))


def _out(defn: SettingDef, value: Value | None, source: str, language: str) -> SettingOut:
    text = labels.load(language).get(defn.key, {})
    return SettingOut(
        key=defn.key,
        label=text.get("label", defn.key),
        help=text.get("help", ""),
        type=defn.type,
        value=value,
        source=source,
        default=defn.default,
        minimum=defn.minimum,
        maximum=defn.maximum,
        choices=list(defn.choices),
        levels=list(defn.levels),
        permission=defn.permission,
        kind=defn.kind,
        risky=defn.risky,
    )


@router.get("", response_model=Envelope[list[SettingOut]])
async def list_settings(
    principal: View,
    session: Db,
    camera_id: uuid.UUID | None = None,
    zone_id: uuid.UUID | None = None,
    rule_id: uuid.UUID | None = None,
) -> JSONResponse:
    site_id = await service.require_site(session)
    rows = await service.effective_all(session, site_id, Scope(camera_id, zone_id, rule_id))
    language = await _language(session)
    keys = client.keys_for(principal)
    return ok(
        [
            _out(d, v, s, language)
            for d, v, s in rows
            if d.key not in client.BUTTON_KEYS and (keys is None or d.key in keys)
        ]
    )


@router.get("/public/language", response_model=Envelope[LanguageOut])
async def site_language(session: Db) -> JSONResponse:
    """No sign in: the sign in page is shown in the site's language too. Nothing else is told."""
    return ok(LanguageOut(language=str(await service.site_value(session, "look.language"))))


@router.get("/{key}", response_model=Envelope[SettingOut])
async def get_setting(
    key: str,
    principal: View,
    session: Db,
    camera_id: uuid.UUID | None = None,
    zone_id: uuid.UUID | None = None,
    rule_id: uuid.UUID | None = None,
) -> JSONResponse:
    client.check(principal, key, for_zone=True)
    site_id = await service.require_site(session)
    value, source = await service.effective(session, site_id, key, camera_id, zone_id, rule_id)
    defn = registry.REGISTRY[key]
    return ok(_out(defn, value, source, await _language(session)))


@router.put("/{key}", response_model=Envelope[EmptyOut])
async def put_setting(key: str, body: SettingSet, principal: Edit, session: Db) -> JSONResponse:
    client.check(principal, key, for_zone=body.level == "zone")
    await service.set_value(
        session, _actor(principal), key, body.level, body.target_id, body.value, body.reason
    )
    return ok({})


@router.delete("/{key}", response_model=Envelope[EmptyOut])
async def delete_setting(
    key: str,
    level: Level,
    principal: Edit,
    session: Db,
    target_id: uuid.UUID | None = None,
    reason: str | None = None,
) -> JSONResponse:
    client.check(principal, key, for_zone=level == "zone")
    await service.reset_value(session, _actor(principal), key, level, target_id, reason)
    return ok({})
