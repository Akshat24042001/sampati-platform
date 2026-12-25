"""Rule routes. GET /rules lists the published rules (screens need each rule's seconds).

Edits (create, change, delete) go to the draft only; publishing is in the versions module.
"""

from __future__ import annotations

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, status
from fastapi.responses import JSONResponse
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.core.deps import db_session
from backend.app.core.responses import Envelope, ok
from backend.app.modules.access.deps import Principal, require_permission
from backend.app.modules.access.permissions import INCIDENTS_VIEW, RULES_MANAGE
from backend.app.modules.rules import service
from backend.app.modules.rules.models import ConfigVersion
from backend.app.modules.rules.schemas import RuleIn, RuleOut, RulesOut, RuleSwitch
from backend.app.modules.settings import service as settings_service
from backend.app.modules.zones import service as zones

router = APIRouter(prefix="/rules", tags=["rules"])

View = Annotated[Principal, Depends(require_permission(INCIDENTS_VIEW))]
Manage = Annotated[Principal, Depends(require_permission(RULES_MANAGE))]
Db = Annotated[AsyncSession, Depends(db_session, scope="function")]


@router.get("", response_model=Envelope[list[RuleOut]])
async def list_rules(_: View, session: Db) -> JSONResponse:
    site_id = await settings_service.require_site(session)
    version = await service.latest_published(session, site_id)
    if version is None:
        return ok([])
    return ok([service.rule_out(r) for r in await service.list_rules(session, version.id)])


@router.get("/edit", response_model=Envelope[RulesOut])
async def editing_rules(_: Manage, session: Db) -> JSONResponse:
    """The draft rules if there is a draft, else the published ones."""
    site_id = await settings_service.require_site(session)
    version = await service.get_draft(session, site_id) or await service.latest_published(session, site_id)
    if version is None:
        return ok(RulesOut(version=None, is_draft=False, rules=[]))
    rows = await service.list_rules(session, version.id)
    return ok(
        RulesOut(
            version=version.number,
            is_draft=version.status == "draft",
            rules=[service.rule_out(r) for r in rows],
        )
    )


async def _draft(session: AsyncSession, principal: Principal) -> tuple[ConfigVersion, set[uuid.UUID]]:
    site_id = await settings_service.require_site(session)
    draft = await zones.ensure_draft(
        session, site_id, actor_label=principal.username, actor_user_id=principal.user_id
    )
    return draft, {z.zone_key for z in await zones.list_for_version(session, draft.id)}


@router.post("", response_model=Envelope[RuleOut], status_code=status.HTTP_201_CREATED)
async def create_rule(body: RuleIn, principal: Manage, session: Db) -> JSONResponse:
    draft, zone_keys = await _draft(session, principal)
    row = await service.create_in_draft(
        session, draft, body, zone_keys, actor_label=principal.username, actor_user_id=principal.user_id
    )
    return ok(service.rule_out(row), status.HTTP_201_CREATED)


@router.put("/{rule_id}", response_model=Envelope[RuleOut])
async def update_rule(rule_id: uuid.UUID, body: RuleIn, principal: Manage, session: Db) -> JSONResponse:
    draft, zone_keys = await _draft(session, principal)
    row = await service.update_in_draft(
        session,
        draft,
        rule_id,
        body,
        zone_keys,
        actor_label=principal.username,
        actor_user_id=principal.user_id,
    )
    return ok(service.rule_out(row))


@router.put("/{rule_id}/enabled", response_model=Envelope[RuleOut])
async def switch_rule(rule_id: uuid.UUID, body: RuleSwitch, principal: Manage, session: Db) -> JSONResponse:
    draft, _ = await _draft(session, principal)
    row = await service.switch_in_draft(
        session,
        draft,
        rule_id,
        body.enabled,
        actor_label=principal.username,
        actor_user_id=principal.user_id,
    )
    return ok(service.rule_out(row))


@router.delete("/{rule_id}", response_model=Envelope[None])
async def delete_rule(rule_id: uuid.UUID, principal: Manage, session: Db) -> JSONResponse:
    draft, _ = await _draft(session, principal)
    await service.delete_in_draft(
        session, draft, rule_id, actor_label=principal.username, actor_user_id=principal.user_id
    )
    return ok(None)
