"""Camera wizard routes (P3-01): privacy tick, no login in replies, a reason for each failed test."""

from __future__ import annotations

import base64
import json
import logging
import uuid
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import av.error
import pytest
from sqlalchemy import select

from backend.app.modules.access.permissions import ADMIN, SUPERVISOR, VIEWER
from backend.app.modules.cameras import wizard
from backend.app.modules.cameras.models import Camera
from backend.app.modules.cameras.probe import (
    MESSAGES,
    FailReason,
    ProbeError,
    ProbeResult,
    ProbeTarget,
    classify,
    pyav_probe,
)
from backend.app.modules.logs.models import AuditLog
from backend.tests.appclient import Env, run
from backend.tests.incident_helpers import site_id
from contracts.secret_store import load_key

URL = "/api/v1/cameras"
PASSWORD = "s3cret-pass"
NEW_PASSWORD = "n3w-secret-pass"
USER = "camuser"
HOST = "10.9.8.7"
JPEG = b"\xff\xd8\xff\xe0fakejpeg"


@pytest.fixture(autouse=True)
def key_file(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[Path]:
    path = tmp_path / "test.key"
    load_key(path)
    monkeypatch.setenv("SAMPATI_KEY_FILE", str(path))
    yield path


class FakeProbe:
    """Stands in for the real connection. Records what it was asked to open."""

    def __init__(self, fail: FailReason | None = None) -> None:
        self.fail = fail
        self.targets: list[ProbeTarget] = []

    def __call__(self, target: ProbeTarget, timeout_s: float) -> ProbeResult:
        self.targets.append(target)
        if self.fail is not None:
            raise ProbeError(self.fail)
        return ProbeResult(codec="h264", width=640, height=360, fps=12.5, jpeg=JPEG)


def _body(name: str, **over: Any) -> dict[str, Any]:
    body: dict[str, Any] = {
        "name": name,
        "host": HOST,
        "port": 554,
        "main_path": "/main",
        "sub_path": "/sub",
        "username": USER,
        "password": PASSWORD,
        "privacy_confirmed": True,
    }
    body.update(over)
    return body


def _hdr(token: str | None) -> dict[str, str]:
    return {"authorization": f"Bearer {token}"}


async def _token(env: Env, role: str) -> dict[str, str]:
    await site_id(env)
    _, token = await env.login(await env.make_user(role))
    return _hdr(token)


def _name() -> str:
    return f"Cam {uuid.uuid4().hex[:8]}"


def _clean(text: str) -> bool:
    return all(s not in text for s in (PASSWORD, NEW_PASSWORD, f"{USER}:", "rtsp://"))


def test_save_without_privacy_is_refused(migrated_db: str) -> None:
    async def scenario(env: Env) -> None:
        admin = await _token(env, ADMIN)
        name = _name()
        r = await env.client.post(URL, json=_body(name, privacy_confirmed=False), headers=admin)
        assert r.status_code == 422
        assert r.json()["data"] is None and "toilets" in r.json()["error"]
        r = await env.client.post(
            URL, json={k: v for k, v in _body(name).items() if k != "privacy_confirmed"}, headers=admin
        )
        assert r.status_code == 422
        async with env.factory() as session:
            assert await session.scalar(select(Camera).where(Camera.name == name)) is None

    run(migrated_db, scenario)


def test_save_stores_privacy_and_audits_it(migrated_db: str) -> None:
    async def scenario(env: Env) -> None:
        admin = await _token(env, ADMIN)
        r = await env.client.post(URL, json=_body(_name()), headers=admin)
        assert r.status_code == 201
        data = r.json()["data"]
        assert data["has_password"] is True and data["enabled"] is True and data["privacy_confirmed_at"]
        async with env.factory() as session:
            rows = (await session.scalars(select(AuditLog).where(AuditLog.entity_id == data["id"]))).all()
            assert {r.action for r in rows} == {"camera.create", "camera.privacy_confirm"}
            privacy = next(r for r in rows if r.action == "camera.privacy_confirm")
            assert privacy.actor_user_id is not None and privacy.actor_label.startswith("admin-")
            assert privacy.new_value == {"privacy_confirmed": True} and privacy.created_at is not None
            camera = await session.get(Camera, uuid.UUID(data["id"]))
            assert camera is not None and camera.privacy_confirmed_by == privacy.actor_label
            assert _clean(json.dumps([[r.old_value, r.new_value, r.reason] for r in rows]))

    run(migrated_db, scenario)


def test_no_reply_from_any_camera_route_has_a_login(
    migrated_db: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    fake = FakeProbe()
    monkeypatch.setattr(wizard, "probe_fn", fake)

    async def scenario(env: Env) -> None:
        admin = await _token(env, ADMIN)
        replies = []
        made = await env.client.post(URL, json=_body(_name()), headers=admin)
        cid = made.json()["data"]["id"]
        replies.append(made)
        replies.append(await env.client.get(URL, headers=admin))
        replies.append(await env.client.get(f"{URL}/{cid}", headers=admin))
        replies.append(await env.client.patch(f"{URL}/{cid}", json={"password": NEW_PASSWORD}, headers=admin))
        replies.append(await env.client.post(f"{URL}/{cid}/disable", headers=admin))
        replies.append(
            await env.client.post(f"{URL}/{cid}/enable", json={"privacy_confirmed": True}, headers=admin)
        )
        replies.append(await env.client.post(f"{URL}/test", json=_body("x"), headers=admin))
        replies.append(await env.client.post(f"{URL}/test", json={"camera_id": cid}, headers=admin))
        replies.append(await env.client.post(URL, json=_body("", privacy_confirmed=False), headers=admin))
        for reply in replies:
            assert _clean(reply.text), reply.request.url
        assert [r.status_code for r in replies[:8]] == [201, 200, 200, 200, 200, 200, 200, 200]

    run(migrated_db, scenario)


def test_edit_without_password_keeps_the_old_one(migrated_db: str, monkeypatch: pytest.MonkeyPatch) -> None:
    fake = FakeProbe()
    monkeypatch.setattr(wizard, "probe_fn", fake)

    async def scenario(env: Env) -> None:
        admin = await _token(env, ADMIN)
        cid = (await env.client.post(URL, json=_body(_name()), headers=admin)).json()["data"]["id"]
        r = await env.client.patch(
            f"{URL}/{cid}", json={"username": "other", "sub_path": "/sub2"}, headers=admin
        )
        assert r.json()["data"]["username"] == "other" and r.json()["data"]["has_password"] is True
        await env.client.post(f"{URL}/test", json={"camera_id": cid}, headers=admin)
        assert fake.targets[-1].password == PASSWORD and fake.targets[-1].path == "/sub2"
        assert fake.targets[-1].username == "other" and fake.targets[-1].host == HOST
        await env.client.patch(f"{URL}/{cid}", json={"password": NEW_PASSWORD}, headers=admin)
        await env.client.post(f"{URL}/test", json={"camera_id": cid}, headers=admin)
        assert fake.targets[-1].password == NEW_PASSWORD
        async with env.factory() as session:
            rows = (await session.scalars(select(AuditLog).where(AuditLog.action == "camera.update"))).all()
            assert [r.new_value for r in rows if r.entity_id == cid] == [
                {"changed": ["sub_path", "username"]},
                {"changed": ["password"]},
            ]

    run(migrated_db, scenario)


def test_enable_needs_privacy_and_disable_does_not(migrated_db: str) -> None:
    async def scenario(env: Env) -> None:
        admin = await _token(env, ADMIN)
        cid = (await env.client.post(URL, json=_body(_name()), headers=admin)).json()["data"]["id"]
        off = await env.client.post(f"{URL}/{cid}/disable", headers=admin)
        assert off.status_code == 200 and off.json()["data"]["enabled"] is False
        refused = await env.client.post(f"{URL}/{cid}/enable", json={}, headers=admin)
        assert refused.status_code == 422 and "toilets" in refused.json()["error"]
        on = await env.client.post(f"{URL}/{cid}/enable", json={"privacy_confirmed": True}, headers=admin)
        assert on.json()["data"]["enabled"] is True
        async with env.factory() as session:
            actions = [
                r.action
                for r in (await session.scalars(select(AuditLog).where(AuditLog.entity_id == cid))).all()
            ]
            assert actions.count("camera.privacy_confirm") == 2
            assert "camera.disable" in actions and "camera.enable" in actions

    run(migrated_db, scenario)


@pytest.mark.parametrize("reason", list(FailReason))
def test_each_failure_reason_reaches_the_screen(
    migrated_db: str, monkeypatch: pytest.MonkeyPatch, reason: FailReason
) -> None:
    monkeypatch.setattr(wizard, "probe_fn", FakeProbe(fail=reason))
    monkeypatch.setattr(wizard, "own_addresses", lambda: ["10.9.8.1"])  # on the camera's network

    async def scenario(env: Env) -> None:
        admin = await _token(env, ADMIN)
        r = await env.client.post(f"{URL}/test", json=_body("x"), headers=admin)
        data = r.json()["data"]
        assert r.status_code == 200 and data["ok"] is False
        assert data["reason"] == reason.value and data["message"] == MESSAGES[reason]
        assert data["image_base64"] is None
        assert _clean(r.text)

    run(migrated_db, scenario)


def test_good_test_returns_a_picture_and_stores_nothing(
    migrated_db: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(wizard, "probe_fn", FakeProbe())

    async def scenario(env: Env) -> None:
        admin = await _token(env, ADMIN)
        r = await env.client.post(f"{URL}/test", json=_body("x"), headers=admin)
        data = r.json()["data"]
        assert data["ok"] and (data["codec"], data["width"], data["height"], data["fps"]) == (
            "h264",
            640,
            360,
            12.5,
        )
        assert base64.b64decode(data["image_base64"]) == JPEG
        async with env.factory() as session:
            audit = (await session.scalars(select(AuditLog).where(AuditLog.action == "camera.test"))).all()
            assert audit and all(JPEG.decode("latin-1") not in json.dumps(a.new_value) for a in audit)
            assert _clean(json.dumps([a.new_value for a in audit]))
        missing = await env.client.post(f"{URL}/test", json={"host": HOST}, headers=admin)
        assert missing.status_code == 422

    run(migrated_db, scenario)


def test_roles_view_or_edit(migrated_db: str) -> None:
    async def scenario(env: Env) -> None:
        admin = await _token(env, ADMIN)
        cid = (await env.client.post(URL, json=_body(_name()), headers=admin)).json()["data"]["id"]
        for role in (SUPERVISOR, VIEWER):
            who = await _token(env, role)
            assert (await env.client.get(URL, headers=who)).status_code == 200
            assert (await env.client.get(f"{URL}/{cid}", headers=who)).status_code == 200
            assert (await env.client.post(URL, json=_body(_name()), headers=who)).status_code == 403
            assert (await env.client.post(f"{URL}/test", json=_body("x"), headers=who)).status_code == 403
            assert (await env.client.post(f"{URL}/{cid}/disable", headers=who)).status_code == 403
            assert (
                await env.client.patch(f"{URL}/{cid}", json={"name": "z"}, headers=who)
            ).status_code == 403
        assert (await env.client.get(URL)).status_code == 401

    run(migrated_db, scenario)


def test_duplicate_name_is_a_plain_conflict(migrated_db: str) -> None:
    async def scenario(env: Env) -> None:
        admin = await _token(env, ADMIN)
        name = _name()
        assert (await env.client.post(URL, json=_body(name), headers=admin)).status_code == 201
        r = await env.client.post(URL, json=_body(name), headers=admin)
        assert r.status_code == 409 and "already exists" in r.json()["error"]

    run(migrated_db, scenario)


def test_av_errors_map_to_plain_reasons() -> None:
    cases = {
        av.error.HTTPUnauthorizedError: FailReason.WRONG_LOGIN,
        av.error.HTTPForbiddenError: FailReason.WRONG_LOGIN,
        av.error.HTTPNotFoundError: FailReason.WRONG_PATH,
        av.error.HTTPBadRequestError: FailReason.WRONG_PATH,
        av.error.HTTPServerError: FailReason.WRONG_PATH,
        av.error.EOFError: FailReason.WRONG_PATH,
        av.error.ConnectionRefusedError: FailReason.UNREACHABLE,
        av.error.TimeoutError: FailReason.TIMED_OUT,
        av.error.DemuxerNotFoundError: FailReason.CODEC_UNSUPPORTED,
        av.error.DecoderNotFoundError: FailReason.CODEC_UNSUPPORTED,
    }
    for cls, reason in cases.items():
        assert classify(cls(1, "x", "y")) is reason, cls
    assert classify(TimeoutError()) is FailReason.TIMED_OUT
    assert classify(OSError("no route")) is FailReason.UNREACHABLE


def test_real_probe_on_a_closed_local_port_says_unreachable_and_logs_no_login(
    caplog: pytest.LogCaptureFixture,
) -> None:
    target = ProbeTarget(host="127.0.0.1", port=1, path="/s", username=USER, password=PASSWORD)
    with caplog.at_level(logging.DEBUG), pytest.raises(ProbeError) as caught:
        pyav_probe(target, 3)
    assert caught.value.reason in (FailReason.UNREACHABLE, FailReason.TIMED_OUT)
    assert PASSWORD not in caplog.text and PASSWORD not in str(caught.value) and PASSWORD not in repr(target)
