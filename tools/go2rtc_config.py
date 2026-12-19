"""Write local/go2rtc.yaml from the enabled RTSP cameras (D30, P3-04).

The file holds camera logins, so it is git-ignored and never printed or logged. This tool logs only the
number of cameras. Usage: .venv/Scripts/python -m tools.go2rtc_config
"""

from __future__ import annotations

import asyncio
import json
import logging
import sys
from pathlib import Path

from sqlalchemy import select

from backend.app.core.database import make_engine, make_session_factory
from backend.app.core.site_models import Site
from backend.app.modules.cameras import service as cameras
from backend.app.modules.cameras import wizard
from backend.app.modules.cameras.models import Camera

logger = logging.getLogger("go2rtc_config")
ROOT = Path(__file__).resolve().parent.parent
CONFIG_PATH = ROOT / "local" / "go2rtc.yaml"
LISTEN_HOST = "127.0.0.1"
API_PORT = 1984
RTSP_PORT = 8554
WEBRTC_PORT = 8555  # kept on loopback; the screens use MSE, not WebRTC


def render(streams: list[tuple[str, str]]) -> str:
    """YAML text for (camera id, sub stream URL with login) pairs. Strings are JSON quoted (valid YAML)."""
    lines = [
        "# Written by tools/go2rtc_config.py. Holds camera logins. Never commit, print or share.",
        "api:",
        f'  listen: "{LISTEN_HOST}:{API_PORT}"',
        "rtsp:",
        f'  listen: "{LISTEN_HOST}:{RTSP_PORT}"',
        "webrtc:",
        f'  listen: "{LISTEN_HOST}:{WEBRTC_PORT}"',
        "log:",
        "  level: error",
        "streams:" if streams else "streams: {}",
    ]
    lines += [f"  {json.dumps(name)}: {json.dumps(url)}" for name, url in streams]
    return "\n".join(lines) + "\n"


def streams_for(rows: list[Camera]) -> list[tuple[str, str]]:
    return [
        (str(c.id), cameras.stream_url(c, "sub"))
        for c in rows
        if c.enabled and c.source_kind == cameras.RTSP_KIND and c.password_enc is not None
    ]


async def load_streams() -> list[tuple[str, str]]:
    engine = make_engine()
    try:
        async with make_session_factory(engine)() as session:
            site = await session.scalar(select(Site).order_by(Site.created_at).limit(1))
            if site is None:
                return []
            return streams_for(list(await wizard.list_cameras(session, site.id)))
    finally:
        await engine.dispose()


def write_config(streams: list[tuple[str, str]], path: Path = CONFIG_PATH) -> int:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(render(streams), encoding="utf-8")
    logger.info("go2rtc config written for %d camera(s)", len(streams))
    return len(streams)


def main() -> int:
    logging.basicConfig(level=logging.INFO, format="%(message)s", stream=sys.stdout)
    write_config(asyncio.run(load_streams()))
    return 0


if __name__ == "__main__":
    sys.exit(main())
