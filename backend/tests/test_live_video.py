"""Live video relay (P3-04): refused without login or permission, bytes pass through."""

from __future__ import annotations

import logging
import uuid

import pytest
from websockets.asyncio.client import connect
from websockets.asyncio.server import ServerConnection, serve
from websockets.exceptions import InvalidStatus, WebSocketException

from backend.app.modules.access.permissions import SUPERVISOR
from backend.app.modules.cameras import service as cameras
from backend.app.modules.live_video import router as live_router
from backend.tests.appclient import Env, run_http
from backend.tests.incident_helpers import site_id
from tools.go2rtc_config import render, write_config

MIME = 'video/mp4; codecs="hvc1.1.6.L120"'
URL_WITH_LOGIN = "rtsp://camuser:s3cret%21@10.9.8.7:554/sub"


async def _fake_go2rtc(connection: ServerConnection) -> None:
    await connection.recv()  # the browser's {"type":"mse"} request
    await connection.send('{"type":"mse","value":"' + MIME.replace('"', '\\"') + '"}')
    await connection.send(b"\x00\x01fmp4")


async def _camera(env: Env) -> uuid.UUID:
    async with env.factory() as session:
        camera = await cameras.create_file_camera(
            session, await site_id(env), f"cam-{uuid.uuid4().hex[:6]}", "clip.mp4", actor_label="test"
        )
        await session.commit()
        return camera.id


def _ws_url(client_base: str, camera: uuid.UUID, token: str | None) -> str:
    query = f"?token={token}" if token else ""
    return client_base.replace("http", "ws") + f"/api/v1/cameras/{camera}/live{query}"


def test_refused_without_login_and_relays_with_it(migrated_db: str, monkeypatch: pytest.MonkeyPatch) -> None:
    async def scenario(env: Env) -> None:
        camera = await _camera(env)
        base = str(env.client.base_url).rstrip("/")
        async with serve(_fake_go2rtc, "127.0.0.1", 0) as fake:
            port = next(iter(fake.sockets)).getsockname()[1]
            monkeypatch.setattr(live_router, "GO2RTC_API", f"127.0.0.1:{port}")
            with pytest.raises(InvalidStatus) as refused:
                async with connect(_ws_url(base, camera, None)):
                    pass
            assert refused.value.response.status_code == 403
            with pytest.raises(InvalidStatus):
                async with connect(_ws_url(base, camera, "not-a-token")):
                    pass
            _, token = await env.login(await env.make_user(SUPERVISOR))
            async with connect(_ws_url(base, camera, token)) as ws:
                await ws.send('{"type":"mse"}')
                assert MIME.replace('"', '\\"') in str(await ws.recv())
                assert await ws.recv() == b"\x00\x01fmp4"
            with pytest.raises(InvalidStatus):  # a camera that does not exist
                async with connect(_ws_url(base, uuid.uuid4(), token)):
                    pass

    run_http(migrated_db, scenario)


def test_refused_without_cameras_view(migrated_db: str) -> None:
    async def scenario(env: Env) -> None:
        camera = await _camera(env)
        base = str(env.client.base_url).rstrip("/")
        _, token = await env.login(await env.make_user("Support"))
        with pytest.raises((InvalidStatus, WebSocketException)):
            async with connect(_ws_url(base, camera, token)):
                pass

    run_http(migrated_db, scenario)


def test_config_holds_streams_on_loopback_only() -> None:
    text = render([("cam-1", URL_WITH_LOGIN)])
    assert f'"cam-1": "{URL_WITH_LOGIN}"' in text
    for line in ("127.0.0.1:1984", "127.0.0.1:8554", "level: error"):
        assert line in text
    assert "0.0.0.0" not in text and '":' not in text.replace('"cam-1":', "")
    assert "streams: {}" in render([])


def test_writing_the_config_logs_no_address(
    tmp_path: pytest.TempPathFactory, caplog: pytest.LogCaptureFixture
) -> None:
    path = tmp_path / "go2rtc.yaml"  # type: ignore[operator]
    with caplog.at_level(logging.DEBUG):
        assert write_config([("cam-1", URL_WITH_LOGIN)], path) == 1
    assert "s3cret" not in caplog.text and "10.9.8.7" not in caplog.text and "camuser" not in caplog.text
    assert URL_WITH_LOGIN in path.read_text(encoding="utf-8")
