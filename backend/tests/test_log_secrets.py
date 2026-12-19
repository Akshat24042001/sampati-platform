"""The /live token must never reach a log line, also through uvicorn's own access log."""

from __future__ import annotations

import logging

from backend.app.modules.access.permissions import SUPERVISOR
from backend.tests.appclient import Env, run_http
from backend.tests.incident_helpers import site_id

PROBE = "SECRETPROBE"


class Collect(logging.Handler):
    def __init__(self) -> None:
        super().__init__(logging.DEBUG)
        self.lines: list[str] = []

    def emit(self, record: logging.LogRecord) -> None:
        if not record.name.startswith(("httpx", "httpcore")):  # the test client's own logs
            self.lines.append(record.getMessage())


def test_live_token_is_not_logged_through_real_uvicorn(migrated_db: str) -> None:
    collected = Collect()

    async def scenario(env: Env) -> None:
        for name in ("", "uvicorn", "uvicorn.access", "sampati.access"):
            logger = logging.getLogger(name)
            logger.addHandler(collected)
            logger.setLevel(logging.DEBUG)
        await site_id(env)
        _, token = await env.login(await env.make_user(SUPERVISOR))
        bad = await env.client.get("/api/v1/live", params={"token": PROBE})
        assert bad.status_code == 401
        async with env.client.stream("GET", "/api/v1/live", params={"token": token}) as response:
            assert response.status_code == 200
        assert any("request start" in line for line in collected.lines)  # our own log still works
        text = "\n".join(collected.lines)
        assert PROBE not in text and str(token) not in text and "token=" not in text

    try:
        run_http(migrated_db, scenario, log_level="info")
    finally:
        for name in ("", "uvicorn", "uvicorn.access", "sampati.access"):
            logging.getLogger(name).removeHandler(collected)
