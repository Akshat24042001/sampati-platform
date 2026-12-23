"""Safety kit routes (D34, D38), Owner and Admin only (`ppe.manage`). Every item is a Preview."""

from __future__ import annotations

import asyncio
import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Response, status
from fastapi.responses import JSONResponse
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.core.deps import db_session
from backend.app.core.responses import Envelope, ok
from backend.app.modules.access.deps import Principal, require_permission
from backend.app.modules.access.permissions import PPE_MANAGE
from backend.app.modules.ppe import service
from backend.app.modules.ppe.models import PpeTest
from backend.app.modules.ppe.schemas import (
    PersonResult,
    PpeItemIn,
    PpeItemOut,
    PpeItemPatch,
    PpeTestIn,
    PpeTestOut,
)
from backend.app.modules.settings import service as settings_service

router = APIRouter(prefix="/ppe", tags=["ppe"])

Manage = Annotated[Principal, Depends(require_permission(PPE_MANAGE))]
Db = Annotated[AsyncSession, Depends(db_session, scope="function")]
IMAGE_TYPE = "image/jpeg"


def _test_out(row: PpeTest) -> PpeTestOut:
    people = None if row.result is None else [PersonResult.model_validate(p) for p in row.result["people"]]
    return PpeTestOut(
        id=row.id,
        camera_id=row.camera_id,
        item_ids=[uuid.UUID(i) for i in row.item_ids],
        status=row.status,  # type: ignore[arg-type]
        message=row.message,
        people=people,
        has_picture=service.picture_path(row.id) is not None,
        created_at=row.created_at,
        finished_at=row.finished_at,
    )


@router.get("/items", response_model=Envelope[list[PpeItemOut]])
async def list_items(principal: Manage, session: Db) -> JSONResponse:
    site_id = await settings_service.require_site(session)
    rows = await service.list_items(
        session, site_id, actor_label=principal.username, actor_user_id=principal.user_id
    )
    return ok([PpeItemOut.model_validate(r) for r in rows])


@router.post("/items", response_model=Envelope[PpeItemOut], status_code=status.HTTP_201_CREATED)
async def create_item(body: PpeItemIn, principal: Manage, session: Db) -> JSONResponse:
    row = await service.create_item(
        session,
        await settings_service.require_site(session),
        body,
        actor_label=principal.username,
        actor_user_id=principal.user_id,
    )
    return ok(PpeItemOut.model_validate(row), status.HTTP_201_CREATED)


@router.patch("/items/{item_id}", response_model=Envelope[PpeItemOut])
async def update_item(item_id: uuid.UUID, body: PpeItemPatch, principal: Manage, session: Db) -> JSONResponse:
    row = await service.update_item(
        session,
        await settings_service.require_site(session),
        item_id,
        body,
        actor_label=principal.username,
        actor_user_id=principal.user_id,
    )
    return ok(PpeItemOut.model_validate(row))


@router.post("/test", response_model=Envelope[PpeTestOut], status_code=status.HTTP_201_CREATED)
async def request_test(body: PpeTestIn, principal: Manage, session: Db) -> JSONResponse:
    row = await service.request_test(
        session,
        await settings_service.require_site(session),
        body,
        actor_label=principal.username,
        actor_user_id=principal.user_id,
    )
    await session.refresh(row)
    return ok(_test_out(row), status.HTTP_201_CREATED)


@router.get("/test/{test_id}", response_model=Envelope[PpeTestOut])
async def get_test(test_id: uuid.UUID, _: Manage, session: Db) -> JSONResponse:
    row = await service.get_test(session, await settings_service.require_site(session), test_id)
    return ok(_test_out(row))


@router.get(
    "/test/{test_id}/picture",
    response_model=None,
    responses={200: {"content": {IMAGE_TYPE: {"schema": {"type": "string", "format": "binary"}}}}},
)
async def test_picture(test_id: uuid.UUID, _: Manage, session: Db) -> Response:
    """The test picture (heads blurred). Needs login and `ppe.manage`."""
    path = await service.picture_file(session, await settings_service.require_site(session), test_id)
    body = await asyncio.to_thread(path.read_bytes)
    return Response(body, media_type=IMAGE_TYPE, headers={"Cache-Control": "private, max-age=600"})
