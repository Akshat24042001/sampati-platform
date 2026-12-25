"""Camera routes for the wizard (P3-01). No reply holds a password or an address with a login."""

from __future__ import annotations

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, status
from fastapi.responses import JSONResponse
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.core.deps import db_session
from backend.app.core.responses import Envelope, ok
from backend.app.modules.access.deps import Principal, require_permission
from backend.app.modules.access.permissions import CAMERAS_EDIT, CAMERAS_VIEW
from backend.app.modules.cameras import restream, wizard
from backend.app.modules.cameras.schemas import (
    CameraCreate,
    CameraEnable,
    CameraOut,
    CameraTestIn,
    CameraTestOut,
    CameraUpdate,
    FoundCamera,
)
from backend.app.modules.settings import service as settings_service

router = APIRouter(prefix="/cameras", tags=["cameras"])

View = Annotated[Principal, Depends(require_permission(CAMERAS_VIEW))]
Edit = Annotated[Principal, Depends(require_permission(CAMERAS_EDIT))]
Db = Annotated[AsyncSession, Depends(db_session, scope="function")]
TEST_TIMEOUT_KEY = "camera.test_timeout_seconds"


async def _site(session: AsyncSession) -> uuid.UUID:
    return await settings_service.require_site(session)


@router.get("", response_model=Envelope[list[CameraOut]])
async def list_cameras(_: View, session: Db) -> JSONResponse:
    rows = await wizard.list_cameras(session, await _site(session))
    return ok([CameraOut.of(r) for r in rows])


@router.post("/find", response_model=Envelope[list[FoundCamera]])
async def find_cameras(_: Edit, session: Db) -> JSONResponse:
    """Look for cameras on this PC's own network. Sends no login."""
    return ok(await wizard.find_cameras(session, await _site(session)))


@router.post("/test", response_model=Envelope[CameraTestOut])
async def test_camera(body: CameraTestIn, principal: Edit, session: Db) -> JSONResponse:
    site_id = await _site(session)
    value, _source = await settings_service.effective(session, site_id, TEST_TIMEOUT_KEY)
    result = await wizard.test_connection(
        session,
        site_id,
        body,
        timeout_s=float(value or 0),
        actor_label=principal.username,
        actor_user_id=principal.user_id,
    )
    return ok(result)


@router.post("", response_model=Envelope[CameraOut], status_code=status.HTTP_201_CREATED)
async def create_camera(body: CameraCreate, principal: Edit, session: Db) -> JSONResponse:
    camera = await wizard.create_from_wizard(
        session, await _site(session), body, actor_label=principal.username, actor_user_id=principal.user_id
    )
    await restream.sync(camera)
    return ok(CameraOut.of(camera), status.HTTP_201_CREATED)


@router.get("/{camera_id}", response_model=Envelope[CameraOut])
async def get_camera(camera_id: uuid.UUID, _: View, session: Db) -> JSONResponse:
    return ok(CameraOut.of(await wizard.get_camera(session, await _site(session), camera_id)))


@router.patch("/{camera_id}", response_model=Envelope[CameraOut])
async def edit_camera(camera_id: uuid.UUID, body: CameraUpdate, principal: Edit, session: Db) -> JSONResponse:
    camera = await wizard.edit_camera(
        session,
        await _site(session),
        camera_id,
        body,
        actor_label=principal.username,
        actor_user_id=principal.user_id,
    )
    await restream.sync(camera)
    return ok(CameraOut.of(camera))


@router.post("/{camera_id}/enable", response_model=Envelope[CameraOut])
async def enable_camera(
    camera_id: uuid.UUID, body: CameraEnable, principal: Edit, session: Db
) -> JSONResponse:
    camera = await wizard.set_enabled(
        session,
        await _site(session),
        camera_id,
        True,
        privacy_confirmed=body.privacy_confirmed,
        actor_label=principal.username,
        actor_user_id=principal.user_id,
    )
    await restream.sync(camera)
    return ok(CameraOut.of(camera))


@router.post("/{camera_id}/disable", response_model=Envelope[CameraOut])
async def disable_camera(camera_id: uuid.UUID, principal: Edit, session: Db) -> JSONResponse:
    camera = await wizard.set_enabled(
        session,
        await _site(session),
        camera_id,
        False,
        privacy_confirmed=False,
        actor_label=principal.username,
        actor_user_id=principal.user_id,
    )
    await restream.sync(camera)
    return ok(CameraOut.of(camera))


@router.delete("/{camera_id}", response_model=Envelope[None])
async def delete_camera(camera_id: uuid.UUID, principal: Edit, session: Db) -> JSONResponse:
    camera = await wizard.delete_camera(
        session,
        await _site(session),
        camera_id,
        actor_label=principal.username,
        actor_user_id=principal.user_id,
    )
    await restream.sync(camera)
    return ok(None)
