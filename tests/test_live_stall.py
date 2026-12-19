"""A camera that stops sending frames, against a throwaway migrated database (P3-03).

The same fake stalling source as `vision/tests/test_live_loop.py`, but through the real store: the
zone turns Unknown within 15 s in the database, no Empty period and no incident come from the stall,
and Healthy returns after the reconnect. The API side (`/api/v1/zones/states` reads these rows) is in
`backend/tests/test_today_states.py`.
"""

from __future__ import annotations

import asyncio
from datetime import datetime, timedelta

from contracts.db import tables as t

# `env` is the module-scoped database fixture of the file-camera test.
from tests.test_vision_service import Env, _person, _rows, _vision_engine, env  # noqa: F401
from vision.camera_runner import CameraRunner
from vision.clock import FakeClock
from vision.detect.fake import FakeDetector
from vision.setup_reader import SetupReader
from vision.store import Store
from vision.tests.live_scenario import UNKNOWN_DEADLINE_SECONDS, stall_and_recover


def test_stalled_camera_zone_is_unknown_in_the_database_within_15_seconds(env: Env) -> None:  # noqa: F811
    checked: list[bool] = []

    async def go() -> None:
        engine = _vision_engine(env)
        try:
            reader = SetupReader(engine)
            await reader.connect()
            setup = await reader.load(env.site)
            assert setup is not None
            cam = setup.cameras[0]
            runner = CameraRunner(
                cam, env.site, setup.zones, setup.zone_smoothing, setup.rules, Store(engine, env.site),
                env.media, FakeDetector([[_person()]]),
            )  # fmt: skip
            clock = FakeClock(cam.created_at + timedelta(hours=1))

            async def at_deadline(last_frame: datetime) -> None:
                periods = sorted(await _rows(env, t.zone_state_periods), key=lambda p: p.started_at)
                open_now = [p for p in periods if p.ended_at is None]
                assert [p.state for p in open_now] == ["unknown"]
                assert open_now[0].started_at <= last_frame + timedelta(seconds=UNKNOWN_DEADLINE_SECONDS)
                health = [h for h in await _rows(env, t.camera_health_periods) if h.ended_at is None]
                assert [(h.healthy, h.reason) for h in health] == [(False, "no_frames")]
                checked.append(True)

            await stall_and_recover(runner, clock, at_deadline)
        finally:
            await engine.dispose()

    asyncio.run(go())
    assert checked == [True]
    periods = sorted(asyncio.run(_rows(env, t.zone_state_periods)), key=lambda p: p.started_at)
    states = [p.state for p in periods]
    # No Empty at all: after a start or reconnect the zone stays Unknown until the smoothing window is covered.
    assert states == ["unknown", "covered", "unknown", "covered"]
    stall = periods[2]  # Unknown during the stall, straight after Covered
    assert periods[1].state == "covered" and periods[1].ended_at == stall.started_at
    assert stall.ended_at is not None and periods[3].started_at >= stall.ended_at
    assert asyncio.run(_rows(env, t.incidents)) == []
    health = sorted(asyncio.run(_rows(env, t.camera_health_periods)), key=lambda h: h.started_at)
    assert [(h.healthy, h.reason) for h in health] == [
        (False, "no_frames"), (True, None), (False, "no_frames"), (True, None),
    ]  # fmt: skip
    assert health[-1].ended_at is None
