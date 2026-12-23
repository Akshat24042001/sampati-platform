"""Vision reports the version it runs; the backend says whether the cameras are updated (item 4),
and a camera switched on or off is passed to go2rtc without a restart (item 5)."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime

import pytest
from sqlalchemy.ext.asyncio import create_async_engine

from backend.app.modules.cameras import restream
from backend.app.modules.cameras import service as cameras_service
from backend.app.modules.cameras.models import Camera
from backend.tests.appclient import Env, run
from backend.tests.incident_helpers import site_id, vision_url
from backend.tests.version_helpers import setup_published
from contracts.db import tables as t

URL = "/api/v1/versions/vision"


def test_status_follows_what_vision_loaded(fresh_db: str) -> None:
    async def scenario(env: Env) -> None:
        _camera, admin = await setup_published(env)
        before = (await env.client.get(URL, headers=admin)).json()["data"]
        assert before == {"published": 1, "loaded": None, "wait_seconds": 30}
        engine = create_async_engine(vision_url(fresh_db))
        async with engine.begin() as conn:
            await conn.execute(
                t.vision_status.insert().values(
                    site_id=await site_id(env), loaded_version=1, updated_at=datetime.now(UTC)
                )
            )
        await engine.dispose()
        after = (await env.client.get(URL, headers=admin)).json()["data"]
        assert after == {"published": 1, "loaded": 1, "wait_seconds": 30}

    run(fresh_db, scenario)


def test_go2rtc_gets_the_stream_when_on_and_loses_it_when_off(monkeypatch: pytest.MonkeyPatch) -> None:
    calls: list[tuple[str, dict[str, str]]] = []

    async def fake(method: str, params: dict[str, str]) -> bool:
        calls.append((method, params))
        return True

    monkeypatch.setattr(restream, "_call", fake)
    monkeypatch.setattr(cameras_service, "stream_url", lambda cam, which="sub": "rtsp://x:y@h/1")
    cam = Camera(id=uuid.uuid4(), source_kind="rtsp", enabled=True, password_enc=b"x")
    import asyncio

    assert asyncio.run(restream.sync(cam))
    cam.enabled = False
    assert asyncio.run(restream.sync(cam))
    assert calls[0][0] == "PUT" and calls[0][1]["name"] == str(cam.id)
    assert calls[1] == ("DELETE", {"src": str(cam.id)})


def test_a_dead_go2rtc_is_not_an_error() -> None:
    import asyncio

    cam = Camera(id=uuid.uuid4(), source_kind="rtsp", enabled=False)
    assert asyncio.run(restream.sync(cam)) is False
