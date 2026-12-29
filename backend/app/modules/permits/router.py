"""Permit to work routes (D43). Reading needs `permits.view`; opening and closing `permits.manage`."""

from __future__ import annotations

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, status
from fastapi.responses import JSONResponse
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.core.deps import db_session
from backend.app.core.responses import Envelope, ok
from backend.app.core.security import utcnow
from backend.app.modules.access import reach
from backend.app.modules.access.deps import Principal, require_permission
from backend.app.modules.access.permissions import PERMITS_MANAGE, PERMITS_VIEW
from backend.app.modules.permits import service
from backend.app.modules.permits.schemas import PermitClose, PermitIn, PermitOut
from backend.app.modules.settings import service as settings_service

router = APIRouter(prefix="/permits", tags=["permits"])

View = Annotated[Principal, Depends(require_permission(PERMITS_VIEW))]
Manage = Annotated[Principal, Depends(require_permission(PERMITS_MANAGE))]
Db = Annotated[AsyncSession, Depends(db_session, scope="function")]


@router.get("", response_model=Envelope[list[PermitOut]])
async def list_permits(principal: View, session: Db, open: bool = False) -> JSONResponse:
    site_id = await settings_service.require_site(session)
    now = utcnow()
    rows = await service.list_permits(session, site_id, now, open_only=open)
    seen = await reach.subjects(session, principal)
    return ok([await service.permit_out(session, r, now) for r in rows if seen is None or r.zone_key in seen])


@router.post("", response_model=Envelope[PermitOut], status_code=status.HTTP_201_CREATED)
async def open_permit(body: PermitIn, principal: Manage, session: Db) -> JSONResponse:
    row = await service.open_permit(
        session,
        await settings_service.require_site(session),
        body,
        actor_label=principal.username,
        actor_user_id=principal.user_id,
    )
    return ok(await service.permit_out(session, row, utcnow()), status.HTTP_201_CREATED)


@router.post("/{permit_id}/close", response_model=Envelope[PermitOut])
async def close_permit(
    permit_id: uuid.UUID, body: PermitClose, principal: Manage, session: Db
) -> JSONResponse:
    row = await service.close_permit(
        session,
        await settings_service.require_site(session),
        permit_id,
        body.note,
        actor_label=principal.username,
        actor_user_id=principal.user_id,
    )
    return ok(await service.permit_out(session, row, utcnow()))
