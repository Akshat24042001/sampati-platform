"""GET /api/v1/live: Server-Sent Events with new incidents, zone states and camera health (R35).

EventSource cannot send headers, so the access token may come in the `token` query parameter.
Never log the URL of this request with its query string.
"""

from __future__ import annotations

import asyncio
import logging
from collections.abc import AsyncIterator
from dataclasses import replace
from typing import Annotated

from fastapi import APIRouter, Depends, Query, Request, status
from fastapi.responses import StreamingResponse
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.core.deps import db_session
from backend.app.core.errors import AppError
from backend.app.modules.access import service as access
from backend.app.modules.access.deps import need
from backend.app.modules.access.permissions import INCIDENTS_VIEW
from backend.app.modules.access.principal import Principal
from backend.app.modules.live.hub import LiveEvent, LiveHub
from backend.app.modules.settings import service as settings_service

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/live", tags=["live"])

HEARTBEAT_SECONDS = 15.0
READY_WAIT_SECONDS = 5.0
RECHECK_SECONDS = 30.0
BEARER_PREFIX = "bearer "
UNAVAILABLE_MESSAGE = "The live channel is not available right now."


async def _site_for_token(
    session: AsyncSession, request: Request, token: str | None
) -> tuple[str, Principal]:
    header = request.headers.get("authorization", "")
    if header.lower().startswith(BEARER_PREFIX):
        token = header[len(BEARER_PREFIX) :].strip()
    principal = await access.authenticate(session, token or "")
    need(principal, INCIDENTS_VIEW)
    site_id = str(await settings_service.require_site(session))
    # A stream can last for hours: give the database connection back before it starts.
    await session.close()
    return site_id, principal


async def _events(
    hub: LiveHub, queue: asyncio.Queue[LiveEvent], session: AsyncSession, who: Principal
) -> AsyncIterator[str]:
    """A person held to some cameras is told that something changed, not what: the screens ask again."""
    loop = asyncio.get_running_loop()
    check_at = loop.time() + RECHECK_SECONDS
    try:
        yield ": connected\n\n"
        while True:
            if loop.time() >= check_at:
                allowed = await access.still_allowed(session, who.user_id, INCIDENTS_VIEW)
                await session.close()
                if not allowed:
                    return
                check_at = loop.time() + RECHECK_SECONDS
            try:
                event = await asyncio.wait_for(queue.get(), HEARTBEAT_SECONDS)
            except TimeoutError:
                yield ": keepalive\n\n"
                continue
            yield (event if who.cameras is None else replace(event, entity_id="")).sse()
    finally:
        hub.unsubscribe(queue)


@router.get(
    "",
    response_class=StreamingResponse,
    responses={
        200: {
            "description": "Server-Sent Events stream of live events.",
            "content": {"text/event-stream": {"schema": {"type": "string"}}},
        }
    },
)
async def live(
    request: Request,
    session: Annotated[AsyncSession, Depends(db_session, scope="function")],
    token: Annotated[str | None, Query()] = None,
) -> StreamingResponse:
    site_id, who = await _site_for_token(session, request, token)
    hub: LiveHub | None = getattr(request.app.state, "live_hub", None)
    if hub is None:
        raise AppError(UNAVAILABLE_MESSAGE, status.HTTP_503_SERVICE_UNAVAILABLE)
    try:
        await asyncio.wait_for(hub.ready.wait(), READY_WAIT_SECONDS)
    except TimeoutError as exc:
        raise AppError(UNAVAILABLE_MESSAGE, status.HTTP_503_SERVICE_UNAVAILABLE) from exc
    queue = hub.subscribe(site_id)
    headers = {"Cache-Control": "no-cache", "X-Accel-Buffering": "no"}
    return StreamingResponse(
        _events(hub, queue, session, who), media_type="text/event-stream", headers=headers
    )
