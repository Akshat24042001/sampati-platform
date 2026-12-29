"""Camera routes for the wizard (P3-01). No reply holds a password or an address with a login."""

from __future__ import annotations

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, status
from fastapi.responses import JSONResponse
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.core.deps import db_session
from backend.app.core.errors import NOT_FOUND_MESSAGE, ConflictError, NotFoundError
from backend.app.core.responses import Envelope, ok
from backend.app.core.security import utcnow
from backend.app.modules.access import reach
from backend.app.modules.access.deps import Principal, require_permission
from backend.app.modules.access.permissions import CAMERAS_EDIT, CAMERAS_VIEW, SETTINGS_EDIT
from backend.app.modules.cameras import restream, wizard
from backend.app.modules.cameras import service as camera_service
from backend.app.modules.cameras.schemas import (
    CameraCreate,
    CameraEnable,
    CameraOut,
    CameraTestIn,
    CameraTestOut,
    CameraUpdate,
    FoundCamera,
)
from backend.app.modules.features import service as features
from backend.app.modules.features.catalog import RANK
from backend.app.modules.settings import service as settings_service

router = APIRouter(prefix="/cameras", tags=["cameras"])

View = Annotated[Principal, Depends(require_permission(CAMERAS_VIEW))]
Edit = Annotated[Principal, Depends(require_permission(CAMERAS_EDIT))]
Settings = Annotated[Principal, Depends(require_permission(SETTINGS_EDIT))]
Db = Annotated[AsyncSession, Depends(db_session, scope="function")]


def _sees_address(principal: Principal) -> bool:
    """Aivaura, and a client who adds the cameras: they typed the address and must be able to mend it."""
    return principal.technical or CAMERAS_EDIT in principal.permissions


CAMERA_LIMIT = "All the cameras in your plan are in use. Contact Aivaura to add more."
LEARN_VIEW_KEY = "health.learn_view_from"
TEST_TIMEOUT_KEY = "camera.test_timeout_seconds"


async def _site(session: AsyncSession) -> uuid.UUID:
    return await settings_service.require_site(session)


@router.get("", response_model=Envelope[list[CameraOut]])
async def list_cameras(principal: View, session: Db) -> JSONResponse:
    rows = await wizard.list_cameras(session, await _site(session))
    return ok([CameraOut.of(r, technical=_sees_address(principal)) for r in rows if principal.sees(r.id)])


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
    limit = (await features.current(session)).limits.cameras
    if limit is not None and await camera_service.count(session) >= limit:
        raise ConflictError(CAMERA_LIMIT)
    camera = await wizard.create_from_wizard(
        session, await _site(session), body, actor_label=principal.username, actor_user_id=principal.user_id
    )
    await restream.sync(camera)
    return ok(CameraOut.of(camera, technical=_sees_address(principal)), status.HTTP_201_CREATED)


@router.get("/{camera_id}", response_model=Envelope[CameraOut])
async def get_camera(camera_id: uuid.UUID, principal: View, session: Db) -> JSONResponse:
    reach.check_camera(principal, camera_id)
    camera = await wizard.get_camera(session, await _site(session), camera_id)
    return ok(CameraOut.of(camera, technical=_sees_address(principal)))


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
    return ok(CameraOut.of(camera, technical=_sees_address(principal)))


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
    return ok(CameraOut.of(camera, technical=_sees_address(principal)))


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
    return ok(CameraOut.of(camera, technical=_sees_address(principal)))


@router.post("/{camera_id}/normal-view", response_model=Envelope[None])
async def learn_normal_view(camera_id: uuid.UUID, principal: Settings, session: Db) -> JSONResponse:
    """Something was moved on purpose: learn this camera's normal view again (D70)."""
    reach.check_camera(principal, camera_id)
    if RANK[principal.features["blocked"]] == 0 and not principal.technical:
        raise NotFoundError(NOT_FOUND_MESSAGE)
    actor = settings_service.Actor(principal.user_id, principal.username, principal.is_owner)
    moment = int(utcnow().timestamp())
    await settings_service.set_value(session, actor, LEARN_VIEW_KEY, "camera", camera_id, moment, None)
    return ok(None)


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
