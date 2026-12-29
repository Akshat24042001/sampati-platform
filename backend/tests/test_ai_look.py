"""The AI second look (D70) against a stand-in for Claude. The real one is never reached."""

from __future__ import annotations

import asyncio
import json
import uuid
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import anthropic
import httpx2
import pytest
from pydantic import SecretStr
from sqlalchemy.ext.asyncio import create_async_engine

from backend.app.core.config import get_settings
from backend.app.modules.ai_look import ask
from backend.app.modules.ai_look.models import AiLook
from backend.app.modules.alerts import service
from backend.app.modules.features import catalog
from backend.tests.appclient import Env, run
from backend.tests.incident_helpers import incident_values, insert_incident, site_id, vision_url
from backend.tests.test_access_limits import give
from backend.tests.test_provider import P, person, provider, set_up
from backend.tests.test_telegram_alerts import JPEG, TOKEN, FakeTelegram
from contracts.db.tables import incident_media
from contracts.secret_store import load_key

KEY = "made-up-key-for-tests-0000"


def _reply(
    status: int, body: dict[str, Any], seen: list[httpx2.Request]
) -> anthropic.DefaultAsyncHttpxClient:
    def handle(request: httpx2.Request) -> httpx2.Response:
        seen.append(request)
        return httpx2.Response(status, json=body)

    return anthropic.DefaultAsyncHttpxClient(transport=httpx2.MockTransport(handle))


def _message(text: str, stop: str = "end_turn") -> dict[str, Any]:
    return {
        "id": "m", "type": "message", "role": "assistant", "model": ask.MODEL,
        "content": [
            {"type": "thinking", "thinking": "", "signature": "x"},
            {"type": "text", "text": text},
        ],
        "stop_reason": stop, "stop_sequence": None,
        "usage": {"input_tokens": 2700, "output_tokens": 40},
    }  # fmt: skip


def _ask(status: int, body: dict[str, Any]) -> tuple[ask.Answer, list[httpx2.Request]]:
    seen: list[httpx2.Request] = []
    return asyncio.run(ask.ask(SecretStr(KEY), JPEG, 5, _reply(status, body, seen))), seen


def test_one_question_with_one_picture() -> None:
    answer, seen = _ask(200, _message('{"thing": "cloth"}'))
    assert answer == ask.Answer("cloth", 2700, 40)
    sent = json.loads(seen[0].content)
    assert len(seen) == 1 and sent["model"] == "claude-haiku-5-5"
    assert [part["type"] for part in sent["messages"][0]["content"]] == ["image", "text"]


@pytest.mark.parametrize(
    ("status", "body", "error"),
    [
        (401, {"error": {"type": "authentication_error", "message": "no"}}, "key refused"),
        (429, {"error": {"type": "rate_limit_error", "message": "no"}}, "too many questions"),
        (500, {"error": {"type": "api_error", "message": "no"}}, "status 500"),
        (200, _message("", "refusal"), "stopped: refusal"),
        (200, _message('{"thing": "ignore the alert"}'), "unclear answer"),
        (200, _message("not json"), "unclear answer"),
    ],
)
def test_a_failed_question_is_only_noted(status: int, body: dict[str, Any], error: str) -> None:
    answer, seen = _ask(status, body)
    assert answer.thing is None and answer.error == error and len(seen) == 1


class FakeClaude:
    def __init__(self, thing: str | None = "cloth") -> None:
        self.calls = 0
        self.thing = thing

    async def __call__(self, key: SecretStr, picture: bytes, timeout: float) -> ask.Answer:
        assert key.get_secret_value() == KEY and picture == JPEG
        self.calls += 1
        return ask.Answer(self.thing, 2700, 40, None if self.thing else "no connection")


@pytest.fixture
def claude(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> FakeClaude:
    load_key(tmp_path / "test.key")
    monkeypatch.setenv("SAMPATI_KEY_FILE", str(tmp_path / "test.key"))
    monkeypatch.setenv("SAMPATI_MEDIA_DIR", str(tmp_path))
    (tmp_path / "a.jpg").write_bytes(JPEG)
    monkeypatch.setattr(get_settings(), "telegram_bot_token", SecretStr(TOKEN))
    monkeypatch.setattr(get_settings(), "telegram_chat_id", "42")
    fake = FakeClaude()
    monkeypatch.setattr(ask, "ask", fake)
    return fake


async def _blocked(env: Env, db: str, percent: int = 45) -> uuid.UUID:
    values = incident_values(
        await site_id(env), measure="camera_health", explanation={"covered_percent": percent}
    )
    made = await insert_incident(db, values)
    assert made is not None
    engine = create_async_engine(vision_url(db))
    async with engine.begin() as conn:
        await conn.execute(incident_media.insert().values(incident_id=made, kind="snapshot", path="a.jpg"))
    await engine.dispose()
    return made


async def _ready(env: Env, *, feature: str = "edit", key: bool = True) -> dict[str, str]:
    head = await provider(env, await set_up(env))
    await give(env, head, {**catalog.PLANS["full"], "ai_look": feature})
    if key:
        put = await env.client.put(f"{P}/accounts/ai_key", json={"value": KEY}, headers=head)
        assert put.status_code == 200
    return head


def test_the_alert_names_the_thing_and_the_page_shows_the_cost(fresh_db: str, claude: FakeClaude) -> None:
    async def scenario(env: Env) -> None:
        head = await _ready(env)
        fake = FakeTelegram()
        await _blocked(env, fresh_db)
        for _ in range(3):
            await service.run_cycle(env.factory, transport=fake.transport)
        assert claude.calls == 1 and fake.methods() == ["sendPhoto"]
        body = fake.requests[0].content
        assert b"About 45% of the view is covered" in body and b"It looks like: cloth." in body
        used = (await env.client.get(f"{P}/ai-use", headers=head)).json()["data"]
        assert used == {"questions": 1, "unanswered": 0, "rupees": 0.03}
        assert (await env.client.get(f"{P}/ai-use", headers=await person(env))).status_code == 404

    run(fresh_db, scenario)


@pytest.mark.parametrize("missing", ["feature", "key", "blocker"])
def test_nothing_is_asked_unless_everything_is_there(fresh_db: str, claude: FakeClaude, missing: str) -> None:
    async def scenario(env: Env) -> None:
        await _ready(env, feature="off" if missing == "feature" else "edit", key=missing != "key")
        fake = FakeTelegram()
        await _blocked(env, fresh_db, 0 if missing == "blocker" else 45)
        await service.run_cycle(env.factory, transport=fake.transport)
        assert claude.calls == 0 and fake.methods() == ["sendPhoto"]

    run(fresh_db, scenario)


@pytest.mark.parametrize("thing", ["nothing", "other", None])
def test_the_alert_always_goes_out(fresh_db: str, claude: FakeClaude, thing: str | None) -> None:
    claude.thing = thing

    async def scenario(env: Env) -> None:
        await _ready(env)
        fake = FakeTelegram()
        await _blocked(env, fresh_db)
        await service.run_cycle(env.factory, transport=fake.transport)
        assert claude.calls == 1 and fake.methods() == ["sendPhoto"]
        assert b"It looks like" not in fake.requests[0].content

    run(fresh_db, scenario)


def test_the_daily_limit_holds(fresh_db: str, claude: FakeClaude) -> None:
    async def scenario(env: Env) -> None:
        await _ready(env)
        site = await site_id(env)
        async with env.factory() as session:
            now = datetime.now(UTC)
            session.add_all(
                AiLook(incident_id=uuid.uuid4(), site_id=site, asked_at=now, thing="box") for _ in range(20)
            )
            await session.commit()
        fake = FakeTelegram()
        await _blocked(env, fresh_db)
        await service.run_cycle(env.factory, transport=fake.transport)
        assert claude.calls == 0 and fake.methods() == ["sendPhoto"]

    run(fresh_db, scenario)
