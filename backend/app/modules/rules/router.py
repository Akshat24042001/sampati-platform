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
from backend.app.core.errors import NOT_FOUND_MESSAGE, NotFoundError
from backend.app.core.responses import Envelope, ok
from backend.app.modules.access import reach
from backend.app.modules.access.deps import Principal, require_permission
from backend.app.modules.access.permissions import INCIDENTS_VIEW, RULES_MANAGE
from backend.app.modules.features import service as features
from backend.app.modules.features.catalog import SiteFeatures
from backend.app.modules.rules import service
from backend.app.modules.rules.models import ConfigVersion
from backend.app.modules.rules.schemas import PPE_MEASURE, RuleIn, RuleOut, RulesOut, RuleSwitch
from backend.app.modules.settings import service as settings_service
from backend.app.modules.use_cases import service as use_cases
from backend.app.modules.use_cases.schemas import RuleChoicesOut
from backend.app.modules.zones import service as zones

router = APIRouter(prefix="/rules", tags=["rules"])

View = Annotated[Principal, Depends(require_permission(INCIDENTS_VIEW))]
Manage = Annotated[Principal, Depends(require_permission(RULES_MANAGE))]
Db = Annotated[AsyncSession, Depends(db_session, scope="function")]


def _shown(
    rows: list[RuleOut], principal: Principal, seen: reach.Subjects, site: SiteFeatures
) -> list[RuleOut]:
    """Without the safety kit its rules are gone. A person held to some cameras sees only those parts."""
    for row in rows:
        row.given = use_cases.runs(site, row)
    if not principal.is_provider:
        rows = [r for r in rows if r.given]
    if principal.features["ppe"] == "off":
        rows = [r for r in rows if r.measure != PPE_MEASURE]
    if seen is None:
        return rows
    allowed = {str(s) for s in seen}
    for row in rows:
        row.zone_ids = [z for z in row.zone_ids if z in allowed]
        row.camera_ids = [c for c in row.camera_ids if c in allowed]
    return [r for r in rows if r.zone_ids or r.camera_ids]


@router.get("", response_model=Envelope[list[RuleOut]])
async def list_rules(principal: View, session: Db) -> JSONResponse:
    site_id = await settings_service.require_site(session)
    version = await service.latest_published(session, site_id)
    if version is None:
        return ok([])
    seen = await reach.subjects(session, principal)
    rows = [service.rule_out(r) for r in await service.list_rules(session, version.id)]
    return ok(_shown(rows, principal, seen, await features.current(session)))


@router.get("/edit", response_model=Envelope[RulesOut])
async def editing_rules(principal: Manage, session: Db) -> JSONResponse:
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
            rules=_shown(
                [service.rule_out(r) for r in rows], principal, None, await features.current(session)
            ),
        )
    )


@router.get("/use-cases", response_model=Envelope[RuleChoicesOut])
async def rule_choices(principal: Manage, session: Db) -> JSONResponse:
    """The use cases this site has, for a new rule (D73)."""
    return ok(await use_cases.choices(session, principal, await settings_service.require_site(session)))


def _check_kit(principal: Principal, body: RuleIn) -> None:
    if body.measure == PPE_MEASURE and principal.features["ppe"] == "off":
        raise NotFoundError(NOT_FOUND_MESSAGE)


async def _draft(session: AsyncSession, principal: Principal) -> tuple[ConfigVersion, set[uuid.UUID]]:
    site_id = await settings_service.require_site(session)
    draft = await zones.ensure_draft(
        session, site_id, actor_label=principal.username, actor_user_id=principal.user_id
    )
    return draft, {z.zone_key for z in await zones.list_for_version(session, draft.id)}


@router.post("", response_model=Envelope[RuleOut], status_code=status.HTTP_201_CREATED)
async def create_rule(body: RuleIn, principal: Manage, session: Db) -> JSONResponse:
    _check_kit(principal, body)
    await use_cases.check_rule(session, principal, body)
    draft, zone_keys = await _draft(session, principal)
    before = await use_cases.cameras_used(session, draft.id)
    row = await service.create_in_draft(
        session, draft, body, zone_keys, actor_label=principal.username, actor_user_id=principal.user_id
    )
    await use_cases.check_cameras(session, before, draft.id)
    return ok(service.rule_out(row), status.HTTP_201_CREATED)


@router.put("/{rule_id}", response_model=Envelope[RuleOut])
async def update_rule(rule_id: uuid.UUID, body: RuleIn, principal: Manage, session: Db) -> JSONResponse:
    _check_kit(principal, body)
    draft, zone_keys = await _draft(session, principal)
    old = await service.saved_rule(session, draft, rule_id)
    await use_cases.check_rule(session, principal, body, old)
    before = await use_cases.cameras_used(session, draft.id)
    row = await service.update_in_draft(
        session,
        draft,
        rule_id,
        body,
        zone_keys,
        actor_label=principal.username,
        actor_user_id=principal.user_id,
    )
    await use_cases.check_cameras(session, before, draft.id)
    return ok(service.rule_out(row))


@router.put("/{rule_id}/enabled", response_model=Envelope[RuleOut])
async def switch_rule(rule_id: uuid.UUID, body: RuleSwitch, principal: Manage, session: Db) -> JSONResponse:
    draft, _ = await _draft(session, principal)
    before = await use_cases.cameras_used(session, draft.id)
    row = await service.switch_in_draft(
        session,
        draft,
        rule_id,
        body.enabled,
        actor_label=principal.username,
        actor_user_id=principal.user_id,
    )
    await use_cases.check_cameras(session, before, draft.id)
    return ok(service.rule_out(row))


@router.delete("/{rule_id}", response_model=Envelope[None])
async def delete_rule(rule_id: uuid.UUID, principal: Manage, session: Db) -> JSONResponse:
    draft, _ = await _draft(session, principal)
    await service.delete_in_draft(
        session, draft, rule_id, actor_label=principal.username, actor_user_id=principal.user_id
    )
    return ok(None)
