"""Detection view routes (P3-05): permission, a fresh frame with its age, stale means Can't see, a stream."""

from __future__ import annotations

import os
import time
import uuid
from pathlib import Path

import pytest

from backend.app.modules.access.permissions import ADMIN, SUPERVISOR
from backend.app.modules.cameras import service as cameras
from backend.tests.appclient import Env, run, run_http
from backend.tests.incident_helpers import site_id

JPEG = b"\xff\xd8\xff\xe0fakejpeg"
STALE_AFTER = 10 + 10  # read timeout default plus the vision heartbeat


async def _camera(env: Env) -> uuid.UUID:
    async with env.factory() as session:
        camera = await cameras.create_file_camera(
            session, await site_id(env), f"cam-{uuid.uuid4().hex[:6]}", "clip.mp4", actor_label="test"
        )
        await session.commit()
        return camera.id


async def _headers(env: Env, role: str) -> dict[str, str]:
    _, token = await env.login(await env.make_user(role))
    return {"Authorization": f"Bearer {token}"}


def _frame(directory: Path, camera: uuid.UUID, age: float = 0.0) -> Path:
    path = directory / f"{camera}.jpg"
    path.write_bytes(JPEG)
    when = time.time() - age
    os.utime(path, (when, when))
    return path


def test_only_detection_view_users_see_frames(
    migrated_db: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("SAMPATI_DETECTION_DIR", str(tmp_path))

    async def scenario(env: Env) -> None:
        camera = await _camera(env)
        _frame(tmp_path, camera, age=1)
        url = f"/api/v1/cameras/{camera}/detection"
        assert (await env.client.get(url)).status_code == 401
        refused = await env.client.get(url, headers=await _headers(env, SUPERVISOR))
        assert refused.status_code == 403
        reply = await env.client.get(url, headers=await _headers(env, ADMIN))
        assert reply.status_code == 200 and reply.content == JPEG
        assert reply.headers["content-type"] == "image/jpeg"
        assert 0.5 <= float(reply.headers["x-frame-age-seconds"]) < 5
        missing = await env.client.get(
            f"/api/v1/cameras/{uuid.uuid4()}/detection", headers=await _headers(env, ADMIN)
        )
        assert missing.status_code == 404

    run(migrated_db, scenario)


def test_an_old_or_missing_frame_says_cant_see(
    migrated_db: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("SAMPATI_DETECTION_DIR", str(tmp_path))

    async def scenario(env: Env) -> None:
        camera = await _camera(env)
        headers = await _headers(env, ADMIN)
        url = f"/api/v1/cameras/{camera}/detection"
        none = await env.client.get(f"{url}/status", headers=headers)
        assert none.json()["data"] == {"fresh": False, "age_seconds": None}
        _frame(tmp_path, camera, age=STALE_AFTER + 5)
        old = await env.client.get(url, headers=headers)
        assert old.status_code == 503 and old.content != JPEG
        assert "Can't see" in old.json()["error"]
        assert (await env.client.get(f"{url}/status", headers=headers)).json()["data"]["fresh"] is False
        _frame(tmp_path, camera, age=0)
        assert (await env.client.get(f"{url}/status", headers=headers)).json()["data"]["fresh"] is True

    run(migrated_db, scenario)


def test_stream_sends_a_part_each_time_the_file_changes(
    migrated_db: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("SAMPATI_DETECTION_DIR", str(tmp_path))

    async def scenario(env: Env) -> None:
        camera = await _camera(env)
        headers = await _headers(env, ADMIN)
        url = f"/api/v1/cameras/{camera}/detection/stream"
        _frame(tmp_path, camera)
        async with env.client.stream("GET", url, headers=headers) as reply:
            assert reply.headers["content-type"].startswith("multipart/x-mixed-replace")
            parts = reply.aiter_bytes()
            first = await anext(parts)
            assert JPEG in first and b"image/jpeg" in first
            path = _frame(tmp_path, camera)
            os.utime(path, (time.time() + 1, time.time() + 1))
            second = await anext(parts)
            assert JPEG in second
        denied = await env.client.get(url, headers=await _headers(env, SUPERVISOR))
        assert denied.status_code == 403

    run_http(migrated_db, scenario)
