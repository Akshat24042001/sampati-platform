"""Camera words hold still (D67): short drops, weak lines, one network notice, one message a day."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta

import pytest

from backend.app.modules.today import camera_status
from backend.app.modules.today.camera_status import Limits, Period, judge, network_down
from backend.app.modules.today.schemas import CamerasStatusOut, CameraStatusName, CameraStatusOut

NOW = datetime(2026, 12, 28, 12, 0, tzinfo=UTC)
LIMITS = Limits(timedelta(seconds=60), 3, timedelta(minutes=30))


def ago(seconds: float) -> datetime:
    return NOW - timedelta(seconds=seconds)


def drops(count: int, *, open_for: float | None = None, reason: str = "no_frames") -> list[Period]:
    """`count` short drops with healthy time between, then healthy, or dropped for `open_for` seconds."""
    out: list[Period] = []
    for n in range(count, 0, -1):
        out += [Period(False, reason, ago(n * 200), ago(n * 200 - 15))]
        out += [Period(True, None, ago(n * 200 - 15), ago((n - 1) * 200) if n > 1 else None)]
    if open_for is not None:
        if out:
            out[-1] = Period(True, None, out[-1].started_at, ago(open_for))
        out.append(Period(False, reason, ago(open_for), None))
    return out


@pytest.mark.parametrize(
    ("periods", "seen", "expected"),
    [
        ([Period(True, None, ago(900), None)], True, "healthy"),
        (drops(2), True, "healthy"),
        (drops(3), True, "weak"),
        (drops(0, open_for=20), False, "reconnecting"),
        (drops(3, open_for=20), False, "weak"),
        (drops(3, open_for=61), False, "cannot_see"),
        (drops(0, open_for=2, reason="dark"), False, "cannot_see"),
        (drops(5, reason="dark"), True, "healthy"),
    ],
)
def test_words_hold_still(periods: list[Period], seen: bool, expected: CameraStatusName) -> None:
    assert judge(periods, seen, ago(1), LIMITS, NOW)[0] == expected


def test_a_partly_blocked_camera_says_so_though_its_open_zones_still_count() -> None:
    blocked = [Period(False, "blocked", ago(120), None)]
    assert judge(blocked, True, ago(1), LIMITS, NOW)[:3] == ("cannot_see", "blocked", ago(120))


def test_a_drop_never_reads_healthy() -> None:
    for seconds in (1, 30, 59, 61, 600):
        assert judge(drops(0, open_for=seconds), False, ago(seconds), LIMITS, NOW)[0] != "healthy"


def test_healthy_word_without_fresh_pictures_is_not_believed() -> None:
    open_healthy = [Period(True, None, ago(900), None)]
    assert judge(open_healthy, False, ago(30), LIMITS, NOW)[0] == "reconnecting"
    assert judge(open_healthy, False, ago(300), LIMITS, NOW)[:2] == ("cannot_see", "no_frames")
    assert judge([], False, None, LIMITS, NOW)[0] == "starting"


def _row(status: CameraStatusName, reason: str | None = None) -> CameraStatusOut:
    return CameraStatusOut(camera_id=uuid.uuid4(), name="Gate", status=status, reason=reason)


def test_network_is_named_only_when_every_camera_keeps_dropping() -> None:
    assert network_down([_row("weak"), _row("cannot_see", "no_frames"), _row("off")])
    assert not network_down([_row("weak"), _row("healthy")])
    assert not network_down([_row("reconnecting", "no_frames"), _row("reconnecting", "no_frames")])
    assert not network_down([_row("cannot_see", "dark"), _row("weak")])
    assert not network_down([_row("weak")])


def test_one_message_a_day(fresh_db: str, monkeypatch: pytest.MonkeyPatch) -> None:
    from backend.app.modules.alerts import connection
    from backend.app.modules.alerts.channels import Channel
    from backend.app.modules.alerts.sending import SendResult
    from backend.tests.appclient import Env, run
    from backend.tests.incident_helpers import site_id

    sent: list[str] = []
    camera = CameraStatusOut(camera_id=uuid.uuid4(), name="Gate <1>", status="weak", drops=4)

    class Phone:
        async def send(self, text: str, photo: object = None) -> SendResult:
            sent.append(text)
            return SendResult(ok=True)

    async def weak(*_: object, **__: object) -> CamerasStatusOut:
        return CamerasStatusOut(cameras=[camera], network_problem=False, window_minutes=30)

    monkeypatch.setattr(camera_status, "camera_statuses", weak)

    async def scenario(env: Env) -> None:
        site = await site_id(env)
        channel = Channel("telegram", "telegram", Phone())
        for hours in (0, 1, 2, 24):
            async with env.factory() as session:
                await connection.tell(
                    session, site, [channel], NOW + timedelta(hours=hours), "Asia/Kolkata", "en"
                )
        assert len(sent) == 2 and "Gate &lt;1&gt;" in sent[0] and "4 times in 30 minutes" in sent[0]

    run(fresh_db, scenario)
