"""Sampati is switched off, comes back, and finds what it missed (D53). Real database, made-up video."""

from __future__ import annotations

import asyncio
import uuid
from datetime import timedelta
from itertools import pairwise

import pytest

from contracts.db import tables as t
from tests.test_vision_service import Env, _rows, _vision_engine, env
from vision.camera_runner import CameraRunner
from vision.catchup import service
from vision.catchup.jobs import JobStore
from vision.catchup.store import CatchupStore
from vision.catchup.tests.fakes import MarkDetector, ScriptVideo, at
from vision.config import VisionConfig
from vision.setup_reader import Setup, SetupReader
from vision.store import Store

__all__ = ["env"]
OFF = 1200.0  # Sampati is back on
GONE = 0.3  # last seen: never exactly when a saved picture was taken
PEOPLE = [(0.0, 400.0), (700.0, OFF)]  # nobody from 400 to 700; the rule allows 30 s
RECORDED = [(0.0, 900.0)]  # the last 5 minutes have no saved video


async def _catch_up(env: Env, cut_after: int | None) -> None:
    engine = _vision_engine(env)
    rests = 0

    async def rest(_: float) -> None:
        nonlocal rests
        rests += 1
        if cut_after is not None and rests >= cut_after:
            raise asyncio.CancelledError

    def make(setup: Setup, camera: uuid.UUID, store: CatchupStore) -> CameraRunner:
        return CameraRunner(
            setup.cameras[0], env.site, setup.zones, setup.zone_smoothing, setup.rules, store, env.media,
            MarkDetector(),
        )  # fmt: skip

    try:
        reader = SetupReader(engine)
        await reader.connect()
        config = VisionConfig(media_dir=env.media)
        work = service.Catchup(engine, reader, env.site, config, JobStore(engine, env.site), make, rest)
        await work.run()
    finally:
        await engine.dispose()


async def _switch_off_and_on(env: Env) -> None:
    """Last seen at T0 with someone there; back on at T0 + OFF. Noted twice, as after a crash at start."""
    engine = _vision_engine(env)
    try:
        live = Store(engine, env.site)
        await live.zone_state(env.zone, at(-60), "covered")
        await live.camera_health(env.camera, at(-60), True, None)
        await live.watermark(env.camera, at(GONE))
        jobs = JobStore(engine, env.site)
        for _ in range(2):
            await jobs.note_gaps({env.camera: [env.zone]}, at(OFF), 30)
        fresh = Store(engine, env.site)  # live goes on from now
        await fresh.zone_state(env.zone, at(OFF + 5), "covered")
        await fresh.watermark(env.camera, at(OFF + 5))
    finally:
        await engine.dispose()


async def _states(env: Env) -> list[tuple[str, float, float | None]]:
    rows = sorted(await _rows(env, t.zone_state_periods), key=lambda r: r.started_at)

    def since(moment: object) -> float | None:
        return None if moment is None else (moment - at(0)).total_seconds()  # type: ignore[operator]

    return [(r.state, since(r.started_at) or 0.0, since(r.ended_at)) for r in rows]


def test_a_simulated_outage(env: Env, monkeypatch: pytest.MonkeyPatch) -> None:
    video = ScriptVideo(RECORDED, PEOPLE)
    monkeypatch.setattr(service, "video_sources", lambda config, setup: [video])
    asyncio.run(_switch_off_and_on(env))

    # Before anything is checked the missed time is Unknown. It never keeps the last state.
    assert asyncio.run(_states(env)) == [
        ("covered", -60, GONE),
        ("unknown", GONE, OFF),
        ("covered", OFF + 5, None),
    ]
    assert len(asyncio.run(_rows(env, t.catchup_jobs))) == 1

    with pytest.raises(asyncio.CancelledError):  # switched off again in the middle
        asyncio.run(_catch_up(env, cut_after=9))
    (job,) = asyncio.run(_rows(env, t.catchup_jobs))
    assert job.status == "running" and at(0) < job.done_to < at(OFF)

    asyncio.run(_catch_up(env, cut_after=None))
    (found,) = asyncio.run(_rows(env, t.incidents))
    assert found.found_late and found.status == "resolved"
    assert at(430) <= found.opened_at <= at(445)
    assert at(700) <= found.condition_ended_at <= at(710)
    media = asyncio.run(_rows(env, t.incident_media, t.incident_media.c.kind == "snapshot"))
    assert len(media) == 1 and (env.media / media[0].path).is_file()

    (job,) = asyncio.run(_rows(env, t.catchup_jobs))
    assert (job.status, job.found, job.no_video_seconds) == ("done", 1, 300)
    assert job.done_to == at(OFF) and job.finished_at is not None

    states = asyncio.run(_states(env))
    assert all(a[2] == b[1] for a, b in pairwise(states[1:-1])), states  # no holes
    assert any(s == "empty" and 400 <= a <= 410 for s, a, _ in states)
    assert ("unknown", 900, OFF) in states  # no video: Unknown, not Empty
    assert states[-1] == ("covered", OFF + 5, None)  # live was not touched
    health = sorted(asyncio.run(_rows(env, t.camera_health_periods)), key=lambda r: r.started_at)
    assert all(a.ended_at == b.started_at for a, b in pairwise(health)), health  # no overlap either
    assert (health[1].started_at, health[-1].ended_at) == (at(GONE), at(OFF))
    assert {h.reason for h in health if h.started_at >= at(900)} == {"system_off"}
    marks = asyncio.run(_rows(env, t.vision_watermarks))
    assert marks[0].last_ts == at(OFF) + timedelta(seconds=5)
    actions = {r.action for r in asyncio.run(_rows(env, t.audit_log))}
    assert {"catchup.create", "catchup.done", "incident.create"} <= actions


def test_a_second_start_has_nothing_left_to_do(env: Env) -> None:
    async def go() -> object:
        engine = _vision_engine(env)
        try:
            return await JobStore(engine, env.site).next_job()
        finally:
            await engine.dispose()

    assert asyncio.run(go()) is None
    assert len(asyncio.run(_rows(env, t.incidents))) == 1
