from __future__ import annotations

import uuid
from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, Depends
from fastapi.responses import JSONResponse
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.core.deps import db_session
from backend.app.core.paging import Page, PageParams, make_page, page_params
from backend.app.core.responses import Envelope, ok
from backend.app.modules.access.deps import Principal, require_permission
from backend.app.modules.access.permissions import AUDIT_VIEW
from backend.app.modules.logs import service
from backend.app.modules.logs.schemas import AuditEntryOut, AuditFilter

router = APIRouter(prefix="/logs", tags=["logs"])


@router.get("/audit", response_model=Envelope[Page[AuditEntryOut]])
async def list_audit(
    _: Annotated[Principal, Depends(require_permission(AUDIT_VIEW))],
    session: Annotated[AsyncSession, Depends(db_session, scope="function")],
    params: Annotated[PageParams, Depends(page_params)],
    action: str | None = None,
    entity_type: str | None = None,
    actor_user_id: uuid.UUID | None = None,
    date_from: datetime | None = None,
    date_to: datetime | None = None,
) -> JSONResponse:
    wanted = AuditFilter(action, entity_type, actor_user_id, date_from, date_to)
    rows, total = await service.list_entries(session, params, wanted)
    items = [AuditEntryOut.model_validate(r) for r in rows]
    return ok(make_page(items, total=total, params=params))
