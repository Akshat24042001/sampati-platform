"""Add or remove a camera in the running go2rtc without a restart (PUT/DELETE /api/streams, verified).

A stream added this way is not saved by go2rtc; tools/go2rtc_config.py writes it again at the next start.
Failures are logged without the address and never block the request. The login stays inside the call.
"""

from __future__ import annotations

import logging
import os

import httpx

from backend.app.modules.cameras import service
from backend.app.modules.cameras.models import Camera

log = logging.getLogger(__name__)
logging.getLogger("httpx").setLevel(logging.WARNING)  # its request line would carry the login

API = os.environ.get("SAMPATI_GO2RTC_API", "127.0.0.1:1984")
TIMEOUT_SECONDS = 3.0


async def _call(method: str, params: dict[str, str]) -> bool:
    try:
        async with httpx.AsyncClient(timeout=TIMEOUT_SECONDS) as client:
            reply = await client.request(method, f"http://{API}/api/streams", params=params)
        return reply.is_success
    except httpx.HTTPError:
        return False


async def sync(camera: Camera) -> bool:
    """Make go2rtc match the camera: add its stream when switched on, drop it when off."""
    name = str(camera.id)
    if not camera.enabled:
        ok = await _call("DELETE", {"src": name})
    elif camera.source_kind == service.RTSP_KIND and camera.password_enc is not None:
        ok = await _call("PUT", {"name": name, "src": service.stream_url(camera, "sub")})
    else:
        return True
    if not ok:
        log.warning("go2rtc not updated for camera %s, restart Sampati to pick it up", name)
    return ok
