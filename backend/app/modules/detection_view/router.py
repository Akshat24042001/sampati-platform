"""Detection view routes (blueprint 3.4, P3-05): the frames vision checked, boxes burnt in, heads blurred.

Needs login and `cameras.detection_view`. A browser image tag cannot send headers, so the token may come
in the `token` query parameter. Never log the URL of these requests with the query string.
"""

from __future__ import annotations

import asyncio
import logging
import uuid
from collections.abc import AsyncIterator
from typing import Annotated

from fastapi import APIRouter, Depends, Query, Request, Response, status
from fastapi.responses import JSONResponse, StreamingResponse
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.core.deps import db_session
from backend.app.core.errors import AppError, NotFoundError
from backend.app.core.responses import Envelope, fail, ok
from backend.app.modules.access import service as access
from backend.app.modules.access.deps import FORBIDDEN_MESSAGE
from backend.app.modules.access.permissions import CAMERAS_DETECTION_VIEW
from backend.app.modules.cameras import service as cameras
from backend.app.modules.detection_view import service
from backend.app.modules.settings import service as settings_service

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/cameras", tags=["detection_view"])

BEARER_PREFIX = "bearer "
IMAGE_TYPE = "image/jpeg"
BOUNDARY = "frame"
STREAM_TYPE = f"multipart/x-mixed-replace; boundary={BOUNDARY}"
AGE_HEADER = "X-Frame-Age-Seconds"
CHECK_SECONDS = 0.1
CANT_SEE = "Can't see this camera right now."
Db = Annotated[AsyncSession, Depends(db_session, scope="function")]


class DetectionStatus(BaseModel):
    fresh: bool
    age_seconds: float | None


async def _limit_for(
    session: AsyncSession, request: Request, camera_id: uuid.UUID, token: str | None
) -> float:
    """Login, permission and camera checks. Returns how old a frame may be before it is stale."""
    header = request.headers.get("authorization", "")
    if header.lower().startswith(BEARER_PREFIX):
        token = header[len(BEARER_PREFIX) :].strip()
    principal = await access.authenticate(session, token or "")
    if CAMERAS_DETECTION_VIEW not in principal.permissions:
        raise AppError(FORBIDDEN_MESSAGE, status.HTTP_403_FORBIDDEN)
    site_id = await settings_service.require_site(session)
    if not await cameras.exists(session, site_id, camera_id):
        raise NotFoundError("That camera was not found.")
    return await service.stale_after(session, site_id, camera_id)


@router.get(
    "/{camera_id}/detection",
    response_model=None,
    responses={200: {"content": {IMAGE_TYPE: {"schema": {"type": "string", "format": "binary"}}}}},
)
async def detection_frame(
    camera_id: uuid.UUID, request: Request, session: Db, token: Annotated[str | None, Query()] = None
) -> Response:
    limit = await _limit_for(session, request, camera_id, token)
    path = service.frame_path(camera_id)
    age = service.frame_age(path)
    if not service.is_fresh(age, limit):
        return fail(CANT_SEE, status.HTTP_503_SERVICE_UNAVAILABLE)
    try:
        body = await asyncio.to_thread(path.read_bytes)
    except FileNotFoundError:
        return fail(CANT_SEE, status.HTTP_503_SERVICE_UNAVAILABLE)
    headers = {"Cache-Control": "no-store", AGE_HEADER: f"{age:.1f}"}
    return Response(body, media_type=IMAGE_TYPE, headers=headers)


@router.get("/{camera_id}/detection/status", response_model=Envelope[DetectionStatus])
async def detection_status(
    camera_id: uuid.UUID, request: Request, session: Db, token: Annotated[str | None, Query()] = None
) -> JSONResponse:
    limit = await _limit_for(session, request, camera_id, token)
    age = service.frame_age(service.frame_path(camera_id))
    return ok(DetectionStatus(fresh=service.is_fresh(age, limit), age_seconds=age))


async def _parts(request: Request, camera_id: uuid.UUID, limit: float) -> AsyncIterator[bytes]:
    """One multipart part each time the file changes, looked at every 100 ms. Stale files are not sent."""
    path = service.frame_path(camera_id)
    last = None
    while not await request.is_disconnected():
        try:
            changed = path.stat().st_mtime_ns
        except FileNotFoundError:
            changed = None
        if changed is not None and changed != last and service.is_fresh(service.frame_age(path), limit):
            try:
                body = await asyncio.to_thread(path.read_bytes)
            except FileNotFoundError:
                body = b""
            last = changed
            if body:
                head = f"--{BOUNDARY}\r\nContent-Type: {IMAGE_TYPE}\r\nContent-Length: {len(body)}\r\n\r\n"
                yield head.encode() + body + b"\r\n"
        await asyncio.sleep(CHECK_SECONDS)


@router.get(
    "/{camera_id}/detection/stream",
    response_class=StreamingResponse,
    responses={200: {"content": {STREAM_TYPE: {"schema": {"type": "string", "format": "binary"}}}}},
)
async def detection_stream(
    camera_id: uuid.UUID, request: Request, session: Db, token: Annotated[str | None, Query()] = None
) -> StreamingResponse:
    limit = await _limit_for(session, request, camera_id, token)
    # A stream can last for hours: give the database connection back before it starts.
    await session.close()
    return StreamingResponse(
        _parts(request, camera_id, limit), media_type=STREAM_TYPE, headers={"Cache-Control": "no-store"}
    )
