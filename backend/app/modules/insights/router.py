"""GET /api/v1/insights: counts for the Reports screen. Needs `reports.view` (D44, D69)."""

from __future__ import annotations

import uuid
from datetime import date
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Query
from fastapi.responses import JSONResponse
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.core.deps import db_session
from backend.app.core.responses import Envelope, ok
from backend.app.modules.access import reach
from backend.app.modules.access.deps import Principal, require_permission
from backend.app.modules.access.permissions import REPORTS_VIEW
from backend.app.modules.insights import service
from backend.app.modules.insights.schemas import InsightsOut

router = APIRouter(prefix="/insights", tags=["insights"])

View = Annotated[Principal, Depends(require_permission(REPORTS_VIEW))]
Db = Annotated[AsyncSession, Depends(db_session, scope="function")]


@router.get("", response_model=Envelope[InsightsOut])
async def insights(
    principal: View,
    session: Db,
    from_day: Annotated[date, Query(alias="from")],
    to_day: Annotated[date, Query(alias="to")],
    zone_key: uuid.UUID | None = None,
    severity: Literal["high", "medium", "low"] | None = None,
) -> JSONResponse:
    seen = await reach.subjects(session, principal)
    data = await service.insights(
        session, from_day, to_day, zone_key=zone_key, severity=severity, subjects=seen
    )
    return ok(data)
