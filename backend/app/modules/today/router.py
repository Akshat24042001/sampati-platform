"""GET /api/v1/zones/states: where every zone stands now and during today (R47)."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends
from fastapi.responses import JSONResponse
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.core.deps import db_session
from backend.app.core.responses import Envelope, ok
from backend.app.modules.access.deps import Principal, require_permission
from backend.app.modules.access.permissions import INCIDENTS_VIEW
from backend.app.modules.today import service
from backend.app.modules.today.schemas import ZoneStatesOut

router = APIRouter(prefix="/zones", tags=["today"])

View = Annotated[Principal, Depends(require_permission(INCIDENTS_VIEW))]
Db = Annotated[AsyncSession, Depends(db_session, scope="function")]


@router.get("/states", response_model=Envelope[ZoneStatesOut])
async def zone_states(_: View, session: Db) -> JSONResponse:
    return ok(await service.zone_states(session))
