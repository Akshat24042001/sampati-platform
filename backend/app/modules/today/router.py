"""GET /api/v1/zones/states: where every zone stands now and during today (R47)."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends
from fastapi.responses import JSONResponse
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.core.deps import db_session
from backend.app.core.responses import Envelope, ok
from backend.app.modules.access import reach
from backend.app.modules.access.deps import Principal, require_permission
from backend.app.modules.access.permissions import INCIDENTS_VIEW
from backend.app.modules.today import camera_status, rule_states, service
from backend.app.modules.today.schemas import CamerasStatusOut, RuleStateOut, ZoneStatesOut

router = APIRouter(prefix="/zones", tags=["today"])
rule_status_router = APIRouter(prefix="/today", tags=["today"])

View = Annotated[Principal, Depends(require_permission(INCIDENTS_VIEW))]
Db = Annotated[AsyncSession, Depends(db_session, scope="function")]


@router.get("/states", response_model=Envelope[ZoneStatesOut])
async def zone_states(principal: View, session: Db) -> JSONResponse:
    out = await camera_status.with_connection(session, await service.zone_states(session))
    seen = await reach.subjects(session, principal)
    if seen is not None:
        out.zones = [z for z in out.zones if z.zone_key in seen]
    return ok(out)


@rule_status_router.get("/rules", response_model=Envelope[list[RuleStateOut]])
async def what_rules_are_doing(principal: View, session: Db) -> JSONResponse:
    return ok(await rule_states.rule_states(session, await reach.subjects(session, principal)))


@rule_status_router.get("/cameras", response_model=Envelope[CamerasStatusOut])
async def how_cameras_are(principal: View, session: Db) -> JSONResponse:
    out = await camera_status.camera_statuses(session)
    out.cameras = [c for c in out.cameras if principal.sees(c.camera_id)]
    return ok(out)
