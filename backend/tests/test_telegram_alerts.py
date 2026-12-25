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
from contracts.db.tables import catchup_jobs, incident_media, incidents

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
        assert f"/incidents/?id={incident}".encode() in body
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
    assert still == "Someone has not moved in Window &lt;side&gt;\n1 person not moving."
    assert messages.meaning(_facts(measure="camera_health")).startswith("Camera cannot see")
    kit = messages.meaning(_facts(measure="people_missing_ppe", items=("Helmet",)))
    assert kit == "Safety kit missing in Window &lt;side&gt;: Helmet\n1 person without the kit."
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


async def _statuses(env: Env, made: list[uuid.UUID]) -> list[str]:
    """Job status per incident, in the order the incidents were made (jobs of one round share a time)."""
    by_incident = {j.incident_id: j.status for j in await _jobs(env)}
    return [by_incident[i] for i in made]


async def _set(env: Env, key: str, value: object) -> None:
    await site_id(env)
    async with env.factory() as session:
        actor = settings_service.Actor(uuid.uuid4(), "test", True)
        await settings_service.set_value(session, actor, key, "site", None, value, None)
        await session.commit()


def test_hourly_cap_holds_alerts_high_still_goes_and_one_summary_names_the_rest(fresh_db: str) -> None:
    fake = FakeTelegram()

    async def scenario(env: Env) -> None:
        await _set(env, "alert.telegram_max_per_hour", 1)
        now = datetime.now(UTC)
        made: list[uuid.UUID] = []
        for i, severity in enumerate(("medium", "medium", "medium", "high")):
            at = now - timedelta(seconds=10 - i)
            made.append(await _incident(env, fresh_db, severity=severity, opened_at=at, condition_since=at))
        start = _later()
        await service.run_cycle(env.factory, transport=fake.transport, now=start)
        assert fake.methods() == ["sendMessage", "sendMessage"]  # the first, and the high one
        assert await _statuses(env, made) == ["sent", "held", "held", "sent"]
        await service.run_cycle(env.factory, transport=fake.transport, now=start + timedelta(minutes=10))
        assert len(fake.requests) == 2  # the summary waits for the summary time
        await service.run_cycle(env.factory, transport=fake.transport, now=start + timedelta(minutes=61))
        assert len(fake.requests) == 3
        summary = fake.requests[2].content.decode()
        assert "Held back 2 alerts in the last hour" in summary and "Open Sampati to see them" in summary
        assert await _statuses(env, made) == ["sent", "summarized", "summarized", "sent"]
        await service.run_cycle(env.factory, transport=fake.transport, now=start + timedelta(minutes=130))
        assert len(fake.requests) == 3  # nothing held any more: no second summary

    run(fresh_db, scenario)


def test_high_goes_over_the_cap_only_while_high_always_is_on(fresh_db: str) -> None:
    fake = FakeTelegram()

    async def scenario(env: Env) -> None:
        await _set(env, "alert.telegram_max_per_hour", 1)
        await _set(env, "alert.telegram_high_always", False)
        now = datetime.now(UTC)
        made: list[uuid.UUID] = []
        for i in range(2):
            at = now - timedelta(seconds=10 - i)
            made.append(await _incident(env, fresh_db, severity="high", opened_at=at, condition_since=at))
        await service.run_cycle(env.factory, transport=fake.transport, now=_later())
        assert await _statuses(env, made) == ["sent", "held"]

    run(fresh_db, scenario)


def test_a_repeat_on_an_incident_sends_no_new_message(fresh_db: str) -> None:
    fake = FakeTelegram()

    async def scenario(env: Env) -> None:
        incident = await _incident(env, fresh_db)
        start = _later()
        await service.run_cycle(env.factory, transport=fake.transport, now=start)
        assert len(fake.requests) == 1
        engine = create_async_engine(vision_url(fresh_db))
        async with engine.begin() as conn:
            await conn.execute(
                incidents.update()
                .where(incidents.c.id == incident)
                .values(repeats=incidents.c.repeats + 5, last_repeat_at=start)
            )
        await engine.dispose()
        await service.run_cycle(env.factory, transport=fake.transport, now=start + timedelta(minutes=5))
        assert len(fake.requests) == 1 and len(await _jobs(env)) == 1

    run(fresh_db, scenario)


def test_summary_text() -> None:
    counts = [("No movement on Office floor", 5), ("Someone entered Window side", 2)]
    text = messages.summary_text(counts, 60, "http://x/incidents/")
    assert text == (
        "Held back 7 alerts in the last hour: No movement on Office floor \u00d75,"
        " Someone entered Window side \u00d72. Open Sampati to see them.\nhttp://x/incidents/"
    )
    assert "in the last 2 hours: A \u00d71." in messages.summary_text([("A", 1)], 120, "l")
    assert "Held back 1 alert in the last 15 minutes" in messages.summary_text([("A", 1)], 15, "l")
    assert messages.headline(_facts()) == "Someone entered Window &lt;side&gt;"


def test_away_summary_text() -> None:
    late = _facts(found_late=True, opened_at=datetime(2026, 12, 23, 15, 44, tzinfo=UTC))
    early = _facts(severity="medium", opened_at=datetime(2026, 12, 23, 14, 0, tzinfo=UTC))
    away = messages.Away(
        datetime(2026, 12, 23, 13, 30, tzinfo=UTC), datetime(2026, 12, 24, 4, 30, tzinfo=UTC), 7500, 0
    )
    lines = messages.away_text([early, late], away, "Asia/Kolkata", "http://x/").split("\n")
    assert lines[0] == "While Sampati was off (23 Dec, 19:00 to 24 Dec, 10:00), 2 things happened:"
    assert lines[1] == "🔴 23 Dec, 21:14 Someone entered Window &lt;side&gt;"  # high priority first
    assert lines[2].startswith("🟠 23 Dec, 19:30")
    assert "no saved video for up to 2 h 5 min" in lines[3]
    assert "nothing was found." in messages.away_text([], away, "Asia/Kolkata", "http://x/")
    many = messages.away_text([late] * 20, away, "Asia/Kolkata", "http://x/")
    assert "and 5 more" in many
    one = messages.opened_text(late, "Asia/Kolkata", "http://x/")
    assert "Found later in saved video. It happened on 23 Dec, 21:14." in one


def test_late_alerts_wait_for_every_job_and_go_out_once(fresh_db: str) -> None:
    fake = FakeTelegram()

    async def scenario(env: Env) -> None:
        site, now = await site_id(env), datetime.now(UTC)
        start, end = now - timedelta(hours=15), now - timedelta(minutes=5)
        engine = create_async_engine(vision_url(fresh_db))

        async def job(status: str) -> uuid.UUID:
            made = uuid.uuid4()
            async with engine.begin() as conn:
                await conn.execute(
                    catchup_jobs.insert().values(
                        id=made, site_id=site, camera_id=uuid.uuid4(), gap_start=start, gap_end=end,
                        done_to=end, status=status, finished_at=now if status == "done" else None,
                    )
                )  # fmt: skip
            return made

        await job("done")
        waiting = await job("running")
        for severity in ("high", "medium"):  # one of them minutes ago: still not told as live
            opened = end if severity == "medium" else start + timedelta(hours=2)
            await _incident(
                env, fresh_db, severity=severity, opened_at=opened, condition_since=opened,
                status="resolved", resolved_at=opened, resolved_reason="auto", found_late=True,
            )  # fmt: skip
        for _ in range(3):
            await service.run_cycle(env.factory, transport=fake.transport, now=_later())
        early = [r.content.decode() for r in fake.requests]
        assert len(early) == 1 and "Found" in early[0], early  # only the high one, without waiting
        async with engine.begin() as conn:
            await conn.execute(
                catchup_jobs.update()
                .where(catchup_jobs.c.id == waiting)
                .values(status="done", finished_at=now)
            )
        await engine.dispose()
        for _ in range(3):
            await service.run_cycle(env.factory, transport=fake.transport, now=_later())
        sent = [r.content.decode() for r in fake.requests]
        assert len(sent) == 2, sent  # then one summary of both, and nothing twice
        assert "2+things+happened" in sent[1] or "2 things happened" in sent[1]

    run(fresh_db, scenario)
