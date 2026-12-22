"""Telegram alerts (D39) against a fake Telegram. The real Telegram is never reached."""

from __future__ import annotations

import logging
import uuid
from datetime import UTC, datetime, timedelta
from pathlib import Path

import httpx
import pytest
from pydantic import SecretStr
from sqlalchemy import select
from sqlalchemy.ext.asyncio import create_async_engine

from backend.app.core.config import get_settings
from backend.app.modules.alerts import messages, service
from backend.app.modules.alerts.models import AlertJob
from backend.app.modules.settings import service as settings_service
from backend.tests.appclient import Env, run
from backend.tests.incident_helpers import incident_values, insert_incident, site_id, vision_url
from contracts.db.tables import incident_media, incidents

TOKEN = "123456:SECRET-TOKEN-VALUE"
JPEG = b"\xff\xd8\xff\xe0blurred"


class FakeTelegram:
    """Records every request; `fail` makes the next calls raise a network error that names the URL."""

    def __init__(self) -> None:
        self.requests: list[httpx.Request] = []
        self.fail = False

    def __call__(self, request: httpx.Request) -> httpx.Response:
        if self.fail:
            raise httpx.ConnectError(f"cannot reach {request.url}")
        self.requests.append(request)
        return httpx.Response(200, json={"ok": True})

    @property
    def transport(self) -> httpx.MockTransport:
        return httpx.MockTransport(self)

    def methods(self) -> list[str]:
        return [r.url.path.rsplit("/", 1)[1] for r in self.requests]


@pytest.fixture(autouse=True)
def _keys(monkeypatch: pytest.MonkeyPatch) -> None:
    settings = get_settings()
    monkeypatch.setattr(settings, "telegram_bot_token", SecretStr(TOKEN))
    monkeypatch.setattr(settings, "telegram_chat_id", "42")


def _later() -> datetime:
    """Past the photo wait, so an incident without a picture is due."""
    return datetime.now(UTC) + timedelta(seconds=30)


async def _incident(env: Env, db: str, **over: object) -> uuid.UUID:
    created = await insert_incident(db, incident_values(await site_id(env), **over))
    assert created is not None
    return created


async def _jobs(env: Env) -> list[AlertJob]:
    async with env.factory() as session:
        return list((await session.scalars(select(AlertJob).order_by(AlertJob.created_at))).all())


def test_new_incident_is_sent_once_with_its_photo(
    fresh_db: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("SAMPATI_MEDIA_DIR", str(tmp_path))
    (tmp_path / "a.jpg").write_bytes(JPEG)
    fake = FakeTelegram()

    async def scenario(env: Env) -> None:
        incident = await _incident(env, fresh_db, compare="gt", threshold=0.0, value=1.0)
        engine = create_async_engine(vision_url(fresh_db))
        async with engine.begin() as conn:
            await conn.execute(
                incident_media.insert().values(incident_id=incident, kind="snapshot", path="a.jpg")
            )
        await engine.dispose()
        for _ in range(3):  # the same incident on every round: still one message
            await service.run_cycle(env.factory, transport=fake.transport)
        assert fake.methods() == ["sendPhoto"]
        body = fake.requests[0].content
        assert JPEG in body and b"Someone entered" in body and b"HIGH" in body
        assert [(j.kind, j.status) for j in await _jobs(env)] == [("opened", "sent")]

    run(fresh_db, scenario)


def test_failure_then_success_is_retried_and_clearing_is_sent_only_when_on(
    fresh_db: str, caplog: pytest.LogCaptureFixture
) -> None:
    fake = FakeTelegram()
    caplog.set_level(logging.DEBUG)

    async def scenario(env: Env) -> None:
        incident = await _incident(env, fresh_db)
        start = _later()
        fake.fail = True
        await service.run_cycle(env.factory, transport=fake.transport, now=start)
        job = (await _jobs(env))[0]
        assert job.status == "pending" and job.attempts == 1 and job.next_try_at > start
        assert TOKEN not in (job.last_error or "")
        fake.fail = False
        await service.run_cycle(env.factory, transport=fake.transport, now=start + timedelta(seconds=5))
        assert fake.methods() == []  # still inside the wait
        await service.run_cycle(env.factory, transport=fake.transport, now=start + timedelta(seconds=120))
        assert fake.methods() == ["sendMessage"]
        engine = create_async_engine(vision_url(fresh_db))
        async with engine.begin() as conn:
            await conn.execute(
                incidents.update()
                .where(incidents.c.id == incident)
                .values(status="resolved", resolved_at=start + timedelta(seconds=150), resolved_reason="auto")
            )
        await engine.dispose()
        await service.run_cycle(env.factory, transport=fake.transport, now=start + timedelta(seconds=160))
        assert fake.methods() == ["sendMessage"]  # Cleared messages are off by default
        async with env.factory() as session:
            actor = settings_service.Actor(uuid.uuid4(), "test", True)
            await settings_service.set_value(
                session, actor, "alert.telegram_send_cleared", "site", None, True, None
            )
            await session.commit()
        await service.run_cycle(env.factory, transport=fake.transport, now=start + timedelta(seconds=170))
        assert fake.methods() == ["sendMessage", "sendMessage"]
        assert b"Cleared" in fake.requests[1].content
        assert [j.status for j in await _jobs(env)] == ["sent", "sent"]

    run(fresh_db, scenario)
    assert TOKEN not in caplog.text


def test_old_incident_is_never_sent_and_toggle_off_sends_nothing(fresh_db: str) -> None:
    fake = FakeTelegram()

    async def scenario(env: Env) -> None:
        old = datetime.now(UTC) - timedelta(hours=3)
        await _incident(env, fresh_db, opened_at=old, condition_since=old)
        await service.run_cycle(env.factory, transport=fake.transport, now=_later())
        assert fake.requests == [] and await _jobs(env) == []
        await _incident(env, fresh_db)
        async with env.factory() as session:
            actor = settings_service.Actor(uuid.uuid4(), "test", True)
            await settings_service.set_value(
                session, actor, "alert.telegram_enabled", "site", None, False, None
            )
            await session.commit()
        await service.run_cycle(env.factory, transport=fake.transport, now=_later())
        assert fake.requests == [] and await _jobs(env) == []

    run(fresh_db, scenario)


def test_nothing_is_sent_without_keys(fresh_db: str, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(get_settings(), "telegram_bot_token", None)
    fake = FakeTelegram()

    async def scenario(env: Env) -> None:
        await _incident(env, fresh_db)
        await service.run_cycle(env.factory, transport=fake.transport, now=_later())
        assert fake.requests == [] and await _jobs(env) == []

    run(fresh_db, scenario)


def _facts(**over: object) -> messages.Facts:
    base: dict[str, object] = {
        "severity": "high", "rule_name": "Keep out", "subject": "Window <side>", "measure": "people_in_zone",
        "compare": "gt", "threshold": 0.0, "value": 1.0,
        "opened_at": datetime(2026, 12, 22, 4, 30, 5, tzinfo=UTC),
    }  # fmt: skip
    base.update(over)
    return messages.Facts(**base)  # type: ignore[arg-type]


def test_message_text() -> None:
    text = messages.opened_text(_facts(), "Asia/Kolkata", "http://x/incidents/")
    assert "🔴 HIGH" in text
    assert "Someone entered Window &lt;side&gt;\n1 person seen inside. Nobody is allowed here." in text
    assert "10:00:05" in text and "http://x/incidents/" in text
    still = messages.meaning(_facts(measure="people_still_in_zone"))
    assert still == "Someone has not moved in Window &lt;side&gt;"
    assert messages.meaning(_facts(measure="camera_health")).startswith("Camera cannot see")
    kit = messages.meaning(_facts(measure="people_missing_ppe", items=("Helmet",)))
    assert kit == "Safety kit missing in Window &lt;side&gt;: Helmet"
    many = messages.meaning(_facts(threshold=3.0, value=5.0))
    assert many == "Too many people in Window &lt;side&gt;\n5 people seen. Allowed up to 3."
    nobody = messages.meaning(_facts(compare="lt", threshold=1.0, value=0.0))
    assert nobody == "Nobody in Window &lt;side&gt;\nNobody seen. At least 1 should be here."
    alone = messages.meaning(_facts(compare="eq", threshold=1.0, value=1.0))
    assert alone == "Only one person in Window &lt;side&gt;\n1 person seen. Nobody should work here alone."
    pair = messages.meaning(_facts(compare="eq", threshold=2.0, value=2.0))
    assert pair == "Exactly 2 people in Window &lt;side&gt;\n2 people seen."
    done = messages.closed_text(_facts(resolved_at=datetime(2026, 12, 22, 4, 35, 8, tzinfo=UTC)))
    assert done == "✅ Cleared: Keep out (5 min 3 s)"
