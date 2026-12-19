"""Camera logins are stored encrypted, never returned, never logged, never audited (P3-02, D30)."""

from __future__ import annotations

import io
import json
import logging
from collections.abc import Iterator
from pathlib import Path

import pytest
from sqlalchemy import select, text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import create_async_engine

from backend.app.core.logging import configure_logging
from backend.app.main import create_app
from backend.app.modules.cameras import service as cameras
from backend.app.modules.cameras.models import Camera
from backend.app.modules.cameras.schemas import CameraOut
from backend.app.modules.logs.models import AuditLog
from backend.tests.appclient import Env, run
from backend.tests.incident_helpers import site_id, vision_url
from contracts.secret_store import load_key
from tools.camera_store import CameraInfo
from tools.import_cameras_db import import_into

PASSWORD = "secret123"
USER = "camuser"
HOST = "10.0.0.1"


@pytest.fixture(autouse=True)
def key_file(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[Path]:
    path = tmp_path / "test.key"
    load_key(path)
    monkeypatch.setenv("SAMPATI_KEY_FILE", str(path))
    yield path


async def _make(env: Env, name: str = "Gate") -> Camera:
    async with env.factory() as session:
        sid = await site_id(env)
        camera = await cameras.create_rtsp_camera(
            session, sid, name, host=HOST, port=554, main_path="/m", sub_path="/s",
            username=USER, password=PASSWORD, actor_label="test",
        )  # fmt: skip
        await session.commit()
        return camera


def test_password_column_holds_ciphertext_and_stream_url_works(migrated_db: str) -> None:
    async def scenario(env: Env) -> None:
        made = await _make(env, "Cipher")
        async with env.factory() as session:
            raw = (
                await session.execute(text("SELECT password_enc FROM cameras WHERE id = :i"), {"i": made.id})
            ).scalar_one()
            assert PASSWORD.encode() not in bytes(raw) and bytes(raw) != PASSWORD.encode()
            camera = await session.get(Camera, made.id)
            assert camera is not None
            assert cameras.stream_url(camera, "sub") == f"rtsp://{USER}:{PASSWORD}@{HOST}:554/s"
            assert cameras.stream_url(camera, "main").endswith("/m")
            assert CameraOut.of(camera).has_password is True
            assert PASSWORD not in CameraOut.of(camera).model_dump_json()

    run(migrated_db, scenario)


def test_audit_rows_name_the_change_but_not_the_value(migrated_db: str) -> None:
    async def scenario(env: Env) -> None:
        made = await _make(env, "Audited")
        async with env.factory() as session:
            await cameras.update_login(
                session, made.site_id, made.id, username="other", password="newsecret456", actor_label="test"
            )
            await session.commit()
        async with env.factory() as session:
            rows = (await session.scalars(select(AuditLog).where(AuditLog.entity_id == str(made.id)))).all()
            assert {r.action for r in rows} == {"camera.create", "camera.update_login"}
            dump = json.dumps([[r.old_value, r.new_value, r.reason, r.actor_label] for r in rows])
            for secret in (PASSWORD, "newsecret456", "other", USER, HOST):
                assert secret not in dump
            update = next(r for r in rows if r.action == "camera.update_login")
            assert update.new_value == {"changed": ["username", "password"]}

    run(migrated_db, scenario)


def test_vision_role_cannot_read_the_password(migrated_db: str) -> None:
    async def scenario(env: Env) -> None:
        made = await _make(env, "Hidden")
        engine = create_async_engine(vision_url(migrated_db))
        try:
            async with engine.connect() as conn:
                name = (
                    await conn.execute(text("SELECT name, host FROM cameras WHERE id = :i"), {"i": made.id})
                ).first()
                assert name is not None
            async with engine.connect() as conn:
                with pytest.raises(DBAPIError, match="permission denied"):
                    await conn.execute(text("SELECT password_enc FROM cameras"))
            async with engine.connect() as conn:
                with pytest.raises(DBAPIError, match="permission denied"):
                    await conn.execute(text("SELECT * FROM cameras"))
        finally:
            await engine.dispose()

    run(migrated_db, scenario)


def test_no_route_reply_carries_a_camera_password() -> None:
    spec = create_app().openapi()
    assert "password_enc" not in json.dumps(spec)
    for path, methods in spec["paths"].items():
        if "camera" not in path:
            continue
        for operation in methods.values():
            assert "password" not in json.dumps(operation["responses"]).lower(), path
    props = spec["components"]["schemas"].get("CameraOut", {}).get("properties", {})
    assert not props or ("has_password" in props and "password" not in props)
    assert set(CameraOut.model_fields) >= {"has_password"}
    assert "password" not in CameraOut.model_fields and "password_enc" not in CameraOut.model_fields


def test_backend_logging_hides_stream_passwords(monkeypatch: pytest.MonkeyPatch) -> None:
    root = logging.getLogger()
    saved, level = root.handlers[:], root.level
    stream = io.StringIO()
    monkeypatch.setattr("sys.stdout", stream)
    try:
        configure_logging("INFO")
        logging.getLogger("t").info("open rtsp://u:%s@10.0.0.1/x", PASSWORD)
        logging.getLogger("t").error(f"failed rtsp://u:{PASSWORD}@10.0.0.1/x")
    finally:
        root.handlers = saved
        root.setLevel(level)
    assert PASSWORD not in stream.getvalue() and "rtsp://***@10.0.0.1/x" in stream.getvalue()


def test_import_is_idempotent_and_logs_no_login(migrated_db: str, caplog: pytest.LogCaptureFixture) -> None:
    infos = [
        CameraInfo("1", "Fake A", HOST, 554, "/m", "/s"),
        CameraInfo("2", "Fake B", "10.0.0.2", 554, "/m", "/s"),
    ]
    logins = {"1": {"username": USER, "password": PASSWORD}, "2": {"username": USER, "password": "pw2"}}

    async def scenario(env: Env) -> None:
        sid = await site_id(env)
        async with env.factory() as session:
            first = await import_into(session, sid, infos, logins)
            await session.commit()
        async with env.factory() as session:
            second = await import_into(session, sid, infos, logins)
            await session.commit()
        assert len(first.created) == 2 and not second.created and not second.updated
        assert len(second.unchanged) == 2
        async with env.factory() as session:
            rows = (await session.scalars(select(Camera).where(Camera.name.in_(["Fake A", "Fake B"])))).all()
            assert len(rows) == 2 and all(not r.enabled and r.source_kind == "rtsp" for r in rows)

    run(migrated_db, scenario)
    assert PASSWORD not in caplog.text
