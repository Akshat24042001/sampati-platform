from __future__ import annotations

import uuid
from datetime import datetime
from typing import Annotated, Any

from fastapi import APIRouter, Depends
from fastapi.responses import JSONResponse
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.core.deps import db_session
from backend.app.core.paging import Page, PageParams, make_page, page_params
from backend.app.core.responses import Envelope, ok
from backend.app.modules.access.deps import Principal, require_permission
from backend.app.modules.access.permissions import AUDIT_VIEW
from backend.app.modules.logs import service
from backend.app.modules.logs.models import AuditLog
from backend.app.modules.logs.schemas import AuditEntryOut, AuditFilter
from backend.app.modules.settings.client import ZONE_KEYS, keys_for

router = APIRouter(prefix="/logs", tags=["logs"])


TECHNICAL_VALUES = frozenset({"host", "port", "main_path", "sub_path", "username", "file_path"})
CAMERA_ENTITY = "camera"


def _settings(principal: Principal) -> frozenset[str] | None:
    keys = keys_for(principal)
    return None if keys is None else keys | ZONE_KEYS


def _plain(values: dict[str, Any] | None) -> dict[str, Any] | None:
    return None if values is None else {k: v for k, v in values.items() if k not in TECHNICAL_VALUES}


def _entry(row: AuditLog, principal: Principal) -> AuditEntryOut:
    out = AuditEntryOut.model_validate(row)
    if row.entity_type == CAMERA_ENTITY and not principal.technical:
        out.old_value, out.new_value = _plain(out.old_value), _plain(out.new_value)
    return out


@router.get("/audit", response_model=Envelope[Page[AuditEntryOut]])
async def list_audit(
    principal: Annotated[Principal, Depends(require_permission(AUDIT_VIEW))],
    session: Annotated[AsyncSession, Depends(db_session, scope="function")],
    params: Annotated[PageParams, Depends(page_params)],
    action: str | None = None,
    entity_type: str | None = None,
    actor_user_id: uuid.UUID | None = None,
    date_from: datetime | None = None,
    date_to: datetime | None = None,
) -> JSONResponse:
    wanted = AuditFilter(action, entity_type, actor_user_id, date_from, date_to, _settings(principal))
    rows, total = await service.list_entries(session, params, wanted)
    items = [_entry(r, principal) for r in rows]
    return ok(make_page(items, total=total, params=params))
