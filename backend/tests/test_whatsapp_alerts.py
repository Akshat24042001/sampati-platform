"""WhatsApp alerts (D63) against a fake WhatsApp and Telegram. The real ones are never reached."""

from __future__ import annotations

import asyncio
import json
import logging
import uuid
from datetime import UTC, datetime, timedelta
from pathlib import Path

import httpx
import pytest
from pydantic import SecretStr
from sqlalchemy import select

from backend.app.core.config import get_settings
from backend.app.core.errors import AppError
from backend.app.modules.access.permissions import OWNER
from backend.app.modules.alerts import channels, service
from backend.app.modules.alerts.models import AlertJob
from backend.app.modules.alerts.whatsapp import DETAIL_LIMIT, TITLE_LIMIT, template_values
from backend.app.modules.logs.models import AuditLog
from backend.app.modules.settings import service as settings_service
from backend.tests.appclient import Env, run
from backend.tests.incident_helpers import incident_values, insert_incident, site_id

TOKEN = "EAAJ-SECRET-WHATSAPP-TOKEN"
FIRST, SECOND = "+919800000001", "+919800000002"
ON, OTHER = "alert.whatsapp_enabled", "alert.telegram_enabled"


class FakeApps:
    """Both apps. `refuse` lists numbers WhatsApp answers with an error; `photo_refused` fails JPEGs."""

    def __init__(self) -> None:
        self.telegram = 0
        self.uploads: list[bytes] = []
        self.messages: list[dict[str, object]] = []
        self.refuse: set[str] = set()
        self.photo_refused = False

    def __call__(self, request: httpx.Request) -> httpx.Response:
        if request.url.host == "api.telegram.org":
            self.telegram += 1
            return httpx.Response(200, json={"ok": True})
        assert request.url.host == "graph.facebook.com"
        assert TOKEN not in str(request.url) and request.headers["Authorization"] == f"Bearer {TOKEN}"
        if request.url.path == "/v27.0/555/media":
            self.uploads.append(request.content)
            if self.photo_refused and b"image/jpeg" in request.content:
                return httpx.Response(400, json={"error": {"message": "(#131053) bad picture"}})
            return httpx.Response(200, json={"id": "media-1"})
        assert request.url.path == "/v27.0/555/messages"
        body = json.loads(request.content)
        if body["to"] in self.refuse:
            details = f"Template missing for {body['to']} with {TOKEN}"
            error = {"message": "(#132001) Template", "code": 132001, "error_data": {"details": details}}
            return httpx.Response(404, json={"error": error})
        self.messages.append(body)
        return httpx.Response(200, json={"messages": [{"id": "wamid.1"}]})

    @property
    def transport(self) -> httpx.MockTransport:
        return httpx.MockTransport(self)

    def sent_to(self) -> list[object]:
        return [m["to"] for m in self.messages]


@pytest.fixture(autouse=True)
def _keys(monkeypatch: pytest.MonkeyPatch) -> None:
    settings = get_settings()
    monkeypatch.setattr(settings, "telegram_bot_token", SecretStr("1:telegram"))
    monkeypatch.setattr(settings, "telegram_chat_id", "42")
    monkeypatch.setattr(settings, "whatsapp_token", SecretStr(TOKEN))
    monkeypatch.setattr(settings, "whatsapp_phone_number_id", "555")
    monkeypatch.setattr(settings, "whatsapp_to", f"{FIRST}, +91 98000-00002")
    monkeypatch.setattr(settings, "whatsapp_template", "sampati_alert")
    monkeypatch.setattr(settings, "whatsapp_template_language", "en")


async def _set(env: Env, key: str, value: bool) -> None:
    await site_id(env)
    async with env.factory() as session:
        actor = settings_service.Actor(uuid.uuid4(), "test", True)
        await settings_service.set_value(session, actor, key, "site", None, value, None)
        await session.commit()


async def _incident(env: Env, db: str, **over: object) -> None:
    now = datetime.now(UTC)
    values = {"opened_at": now, "condition_since": now, **over}
    assert await insert_incident(db, incident_values(await site_id(env), **values)) is not None


def _later(seconds: int = 30) -> datetime:
    return datetime.now(UTC) + timedelta(seconds=seconds)


@pytest.mark.parametrize(
    ("telegram", "whatsapp", "want"),
    [(True, False, (1, 0)), (False, True, (0, 2)), (True, True, (1, 2)), (False, False, (0, 0))],
)
def test_the_two_switches_decide_where_an_alert_goes(
    fresh_db: str, telegram: bool, whatsapp: bool, want: tuple[int, int]
) -> None:
    fake = FakeApps()

    async def scenario(env: Env) -> None:
        await _set(env, OTHER, telegram)
        await _set(env, ON, whatsapp)
        await _incident(env, fresh_db)
        for _ in range(3):  # the same incident on every round: still one message for each person
            await service.run_cycle(env.factory, transport=fake.transport, now=_later())
        assert (fake.telegram, len(fake.messages)) == want

    run(fresh_db, scenario)


def test_message_is_the_approved_template_with_a_picture_and_two_values(fresh_db: str) -> None:
    fake = FakeApps()

    async def scenario(env: Env) -> None:
        await _set(env, ON, True)
        await _incident(env, fresh_db, compare="gt", threshold=0.0, value=1.0)
        await service.run_cycle(env.factory, transport=fake.transport, now=_later())
        assert fake.sent_to() == [FIRST, SECOND]
        assert all(b"\x89PNG" in upload for upload in fake.uploads)  # no picture: the Sampati card
        template = fake.messages[0]["template"]
        assert isinstance(template, dict)
        assert (template["name"], template["language"]) == ("sampati_alert", {"code": "en"})
        header, body = template["components"]
        assert header["parameters"] == [{"type": "image", "image": {"id": "media-1"}}]
        title, detail = (p["text"] for p in body["parameters"])
        assert "HIGH" in title and "<b>" not in title
        assert "Someone entered" in detail and "/incidents/?id=" in detail and "\n" not in detail
        async with env.factory() as session:
            jobs = (await session.scalars(select(AlertJob).where(AlertJob.channel != "telegram"))).all()
            audit = [str(a.new_value) for a in (await session.scalars(select(AuditLog))).all()]
        assert len({j.channel for j in jobs}) == 2 and all(j.status == "sent" for j in jobs)
        kept = " ".join([*(j.channel for j in jobs), *audit])
        assert "9800000001" not in kept and "9800000002" not in kept  # no phone numbers are stored

    run(fresh_db, scenario)


def test_one_failing_number_is_retried_alone_and_no_secret_is_kept(
    fresh_db: str, caplog: pytest.LogCaptureFixture
) -> None:
    fake = FakeApps()
    caplog.set_level(logging.DEBUG)

    async def scenario(env: Env) -> None:
        await _set(env, ON, True)
        await _incident(env, fresh_db)
        fake.refuse = {FIRST}
        await service.run_cycle(env.factory, transport=fake.transport, now=_later())
        assert fake.telegram == 1 and fake.sent_to() == [SECOND]
        async with env.factory() as session:
            waiting = (await session.scalars(select(AlertJob).where(AlertJob.status == "pending"))).one()
        assert "132001" in str(waiting.last_error)
        assert TOKEN not in str(waiting.last_error) and "9800000001" not in str(waiting.last_error)
        fake.refuse = set()
        await service.run_cycle(env.factory, transport=fake.transport, now=_later(120))
        assert fake.telegram == 1 and fake.sent_to() == [SECOND, FIRST]

    run(fresh_db, scenario)
    assert TOKEN not in caplog.text and "9800000001" not in caplog.text


def test_switching_on_does_not_send_alerts_from_before(fresh_db: str) -> None:
    fake = FakeApps()

    async def scenario(env: Env) -> None:
        await _incident(env, fresh_db)
        await _set(env, ON, True)
        await service.run_cycle(env.factory, transport=fake.transport, now=_later())
        assert fake.telegram == 1 and fake.messages == []
        await _incident(env, fresh_db, subject_id=uuid.uuid4(), rule_key=uuid.uuid4())
        await service.run_cycle(env.factory, transport=fake.transport, now=_later())
        assert fake.telegram == 2 and len(fake.messages) == 2

    run(fresh_db, scenario)


@pytest.mark.parametrize(
    ("field", "value", "name"),
    [
        ("whatsapp_token", None, "SAMPATI_WHATSAPP_TOKEN"),
        ("whatsapp_token", SecretStr(""), "SAMPATI_WHATSAPP_TOKEN"),
        ("whatsapp_phone_number_id", "", "SAMPATI_WHATSAPP_PHONE_NUMBER_ID"),
        ("whatsapp_phone_number_id", FIRST, "SAMPATI_WHATSAPP_PHONE_NUMBER_ID"),
        ("whatsapp_to", "", "SAMPATI_WHATSAPP_TO"),
        ("whatsapp_to", "9800000001", "SAMPATI_WHATSAPP_TO"),  # no country code: could reach a stranger
        ("whatsapp_to", f"{FIRST}, 9800000002", "SAMPATI_WHATSAPP_TO"),
    ],
)
def test_whatsapp_stays_locked_until_its_details_are_right(
    fresh_db: str, monkeypatch: pytest.MonkeyPatch, field: str, value: object, name: str
) -> None:
    fake = FakeApps()

    async def scenario(env: Env) -> None:
        await _set(env, ON, True)  # switched on while it was ready
        monkeypatch.setattr(get_settings(), field, value)
        await _incident(env, fresh_db)
        await service.run_cycle(env.factory, transport=fake.transport, now=_later())
        assert fake.telegram == 1 and fake.uploads == [] and fake.messages == []
        with pytest.raises(AppError, match="not set up"):
            await _set(env, ON, True)
        await _set(env, ON, False)  # switching off always works
        _, token = await env.login(await env.make_user(OWNER))
        headers = {"Authorization": f"Bearer {token}"}
        reply = await env.client.get("/api/v1/alert-apps", headers=headers)
        apps = {a["app"]: a for a in reply.json()["data"]}
        assert apps["telegram"] == {"app": "telegram", "enabled": True, "ready": True}
        assert apps["whatsapp"] == {"app": "whatsapp", "enabled": False, "ready": False}
        assert name not in reply.text
        test = await env.client.post("/api/v1/alert-apps/whatsapp/test", headers=headers)
        assert test.status_code == 409 and "not set up" in test.json()["error"]
        assert (await env.client.post("/api/v1/alert-apps/sms/test", headers=headers)).status_code == 404

    run(fresh_db, scenario)


def test_test_message_goes_to_everyone_or_tells_why_not(fresh_db: str) -> None:
    fake = FakeApps()

    async def scenario(env: Env) -> None:
        await site_id(env)
        actor = settings_service.Actor(uuid.uuid4(), "test", True)
        async with env.factory() as session:
            await channels.send_test(session, actor, "whatsapp", fake.transport)
            assert fake.sent_to() == [FIRST, SECOND]
            fake.refuse = {SECOND}
            with pytest.raises(AppError, match="132001") as failed:
                await channels.send_test(session, actor, "whatsapp", fake.transport)
            assert TOKEN not in str(failed.value) and "9800000002" not in str(failed.value)

    run(fresh_db, scenario)


def test_a_refused_picture_is_replaced_by_the_card(tmp_path: Path) -> None:
    fake = FakeApps()
    fake.photo_refused = True
    photo = tmp_path / "a.jpg"
    photo.write_bytes(b"\xff\xd8\xff")
    client = channels.open_app("whatsapp", get_settings(), 5, fake.transport)[0].client
    assert asyncio.run(client.send("Title\nDetail", photo)).ok
    assert [b"image/png" in upload for upload in fake.uploads] == [False, True]
    assert len(fake.messages) == 1


def test_template_values() -> None:
    assert template_values("🔴 HIGH <b>A &amp; B</b>\nOne.\n10:00\nhttp://x/?id=1") == (
        "🔴 HIGH A & B",
        "One. | 10:00 | http://x/?id=1",
    )
    assert template_values("✅ Cleared: Gate (5 s)") == ("✅ Cleared: Gate (5 s)", "-")
    title, detail = template_values("word " * 100 + "\n" + "more " * 400 + "\nhttp://x/")
    assert len(title) <= TITLE_LIMIT and title.endswith("word")
    assert detail.startswith("word") and detail.endswith("… | http://x/")
    assert len(detail) <= DETAIL_LIMIT + len("… | http://x/")
