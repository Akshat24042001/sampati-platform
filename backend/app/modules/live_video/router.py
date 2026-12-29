"""WS /api/v1/cameras/{id}/live: live video for the screens, relayed from go2rtc (D30, P3-04).

go2rtc listens on 127.0.0.1 only; this route is the only way a browser reaches it. It checks login and
`cameras.view` before it accepts. Browsers cannot set headers on a WebSocket, so the access token may come in
the `token` query parameter. Never log the URL of this request with its query string. No transcoding.
"""

from __future__ import annotations

import asyncio
import contextlib
import logging
import os
import uuid
from typing import Annotated

import httpx
from fastapi import APIRouter, Depends, Query, Response, WebSocket, WebSocketDisconnect
from sqlalchemy.ext.asyncio import AsyncSession
from starlette.websockets import WebSocketState
from websockets.asyncio.client import ClientConnection, connect
from websockets.exceptions import WebSocketException

from backend.app.core.deps import db_session
from backend.app.core.errors import AppError, NotFoundError
from backend.app.core.responses import fail
from backend.app.modules.access import reach
from backend.app.modules.access import service as access
from backend.app.modules.access.deps import Principal, require_permission
from backend.app.modules.access.permissions import CAMERAS_VIEW
from backend.app.modules.cameras import service as cameras
from backend.app.modules.settings import service as settings_service

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/cameras", tags=["live_video"])

BEARER_PREFIX = "bearer "
GO2RTC_API = os.environ.get("SAMPATI_GO2RTC_API", "127.0.0.1:1984")
CLOSE_POLICY = 1008  # refused: no login, no permission or no such camera
CLOSE_UNAVAILABLE = 1013
MAX_FRAME_BYTES = 8 * 1024 * 1024
PICTURE_TIMEOUT_SECONDS = 5.0
RECHECK_SECONDS = 15.0
IMAGE_TYPE = "image/jpeg"
NO_PICTURE = "No picture from this camera right now. Check that the camera is on and try again."


async def _allowed(
    session: AsyncSession, websocket: WebSocket, camera_id: uuid.UUID, token: str | None
) -> uuid.UUID | None:
    """The person watching, or None when they may not."""
    header = websocket.headers.get("authorization", "")
    if header.lower().startswith(BEARER_PREFIX):
        token = header[len(BEARER_PREFIX) :].strip()
    try:
        principal = await access.authenticate(session, token or "")
        if CAMERAS_VIEW not in principal.permissions or not principal.sees(camera_id):
            return None
        site_id = await settings_service.require_site(session)
        return principal.user_id if await cameras.exists(session, site_id, camera_id) else None
    except AppError:
        return None


async def _until_not_allowed(session: AsyncSession, user_id: uuid.UUID, camera_id: uuid.UUID) -> None:
    """Returns when the person is switched off or loses this camera, which ends the video."""
    while True:
        await asyncio.sleep(RECHECK_SECONDS)
        allowed = await access.still_allowed(session, user_id, CAMERAS_VIEW, camera_id)
        await session.close()
        if not allowed:
            return


async def _browser_to_go2rtc(websocket: WebSocket, upstream: ClientConnection) -> None:
    send = upstream.send
    while True:
        message = await websocket.receive()
        if message["type"] == "websocket.disconnect":
            return
        data = message.get("text")
        await send(data if data is not None else message.get("bytes", b""))


async def _go2rtc_to_browser(websocket: WebSocket, upstream: ClientConnection) -> None:
    async for frame in upstream:
        if isinstance(frame, str):
            await websocket.send_text(frame)
        else:
            await websocket.send_bytes(frame)


@router.websocket("/{camera_id}/live")
async def camera_live(
    websocket: WebSocket,
    camera_id: uuid.UUID,
    session: Annotated[AsyncSession, Depends(db_session, scope="function")],
    token: Annotated[str | None, Query()] = None,
) -> None:
    user_id = await _allowed(session, websocket, camera_id, token)
    # A stream can last for hours: give the database connection back before it starts.
    await session.close()
    if user_id is None:
        await websocket.close(code=CLOSE_POLICY)
        return
    url = f"ws://{GO2RTC_API}/api/ws?src={camera_id}"
    try:
        async with connect(url, max_size=MAX_FRAME_BYTES, open_timeout=5) as upstream:
            await websocket.accept()
            tasks = [
                asyncio.create_task(_browser_to_go2rtc(websocket, upstream)),
                asyncio.create_task(_go2rtc_to_browser(websocket, upstream)),
                asyncio.create_task(_until_not_allowed(session, user_id, camera_id)),
            ]
            _, pending = await asyncio.wait(tasks, return_when=asyncio.FIRST_COMPLETED)
            for task in pending:
                task.cancel()
    except (OSError, WebSocketException, WebSocketDisconnect, TimeoutError):
        logger.info("live video ended for a camera")
    finally:
        if websocket.client_state == WebSocketState.CONNECTED:
            with contextlib.suppress(RuntimeError):
                await websocket.close(code=CLOSE_UNAVAILABLE)


@router.get(
    "/{camera_id}/picture",
    response_model=None,
    responses={200: {"content": {IMAGE_TYPE: {"schema": {"type": "string", "format": "binary"}}}}},
)
async def camera_picture(
    camera_id: uuid.UUID,
    principal: Annotated[Principal, Depends(require_permission(CAMERAS_VIEW))],
    session: Annotated[AsyncSession, Depends(db_session, scope="function")],
) -> Response:
    """One frozen JPEG from go2rtc (`/api/frame.jpeg?src=`, from its API docs; not verified here)."""
    reach.check_camera(principal, camera_id)
    if not await cameras.exists(session, await settings_service.require_site(session), camera_id):
        raise NotFoundError("That camera was not found.")
    await session.close()
    try:
        async with httpx.AsyncClient(timeout=PICTURE_TIMEOUT_SECONDS) as client:
            reply = await client.get(f"http://{GO2RTC_API}/api/frame.jpeg", params={"src": str(camera_id)})
    except httpx.HTTPError:
        logger.info("no picture from go2rtc for a camera")
        return fail(NO_PICTURE, 503)
    if reply.status_code != 200 or not reply.content:
        return fail(NO_PICTURE, 503)
    return Response(reply.content, media_type=IMAGE_TYPE, headers={"Cache-Control": "no-store"})
