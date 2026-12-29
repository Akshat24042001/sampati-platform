"""Version routes (blueprint 4.4): list, See changes, publish the draft, discard it, undo to an older one."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends
from fastapi.responses import JSONResponse
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.core.deps import db_session
from backend.app.core.responses import Envelope, ok
from backend.app.modules.access.deps import Principal, require_permission
from backend.app.modules.access.permissions import RULES_MANAGE, ZONES_MANAGE
from backend.app.modules.rules import service as rules
from backend.app.modules.settings import service as settings_service
from backend.app.modules.use_cases import service as use_cases
from backend.app.modules.versions import service
from backend.app.modules.versions.schemas import ChangesOut, PublishIn, VersionOut, VisionVersionOut

router = APIRouter(prefix="/versions", tags=["versions"])

Manage = Annotated[Principal, Depends(require_permission(RULES_MANAGE, ZONES_MANAGE))]
Db = Annotated[AsyncSession, Depends(db_session, scope="function")]


@router.get("", response_model=Envelope[list[VersionOut]])
async def list_versions(_: Manage, session: Db) -> JSONResponse:
    return ok(await service.list_versions(session, await settings_service.require_site(session)))


@router.get("/vision", response_model=Envelope[VisionVersionOut])
async def vision_version(_: Manage, session: Db) -> JSONResponse:
    return ok(await service.vision_version(session, await settings_service.require_site(session)))


@router.get("/draft/changes", response_model=Envelope[ChangesOut])
async def draft_changes(_: Manage, session: Db) -> JSONResponse:
    return ok(await service.changes(session, await settings_service.require_site(session)))


@router.post("/draft/publish", response_model=Envelope[VersionOut])
async def publish(body: PublishIn, principal: Manage, session: Db) -> JSONResponse:
    site_id = await settings_service.require_site(session)
    out = await service.publish(
        session, site_id, body.note, actor_label=principal.username, actor_user_id=principal.user_id
    )
    return ok(out)


@router.delete("/draft", response_model=Envelope[None])
async def discard(principal: Manage, session: Db) -> JSONResponse:
    site_id = await settings_service.require_site(session)
    await service.discard(session, site_id, actor_label=principal.username, actor_user_id=principal.user_id)
    return ok(None)


@router.post("/{number}/restore", response_model=Envelope[VersionOut])
async def restore(number: int, body: PublishIn, principal: Manage, session: Db) -> JSONResponse:
    site_id = await settings_service.require_site(session)
    live = await rules.latest_published(session, site_id)
    before = await use_cases.cameras_used(session, live.id) if live else {}
    out = await service.restore(
        session, site_id, number, body.note, actor_label=principal.username, actor_user_id=principal.user_id
    )
    now = await rules.latest_published(session, site_id)
    if now is not None:
        await use_cases.check_cameras(session, before, now.id)
    return ok(out)
