"""A catch-up cut off after every piece finds the same as one that was never cut off (D53)."""

from __future__ import annotations

import asyncio
from typing import Any

import pytest
from sqlalchemy import delete
from sqlalchemy.ext.asyncio import create_async_engine

from contracts.db import tables as t
from tests.test_catchup import GONE, OFF, _catch_up, _switch_off_and_on
from tests.test_vision_service import Env, _owner_url, _rows, env
from vision.catchup import service
from vision.catchup.tests.fakes import ScriptVideo, at

__all__ = ["env"]
WRITTEN = (
    t.incident_media, t.incidents, t.zone_samples, t.zone_state_periods, t.camera_health_periods,
    t.catchup_jobs, t.vision_watermarks,
)  # fmt: skip
# Gone at 95, back 500 to 620 (the alert ends), then gone to the end: a repeat, as the quiet time is 600 s.
PEOPLE = [(0.0, 95.0), (500.0, 620.0)]
COLUMNS = (
    "opened_at", "condition_since", "resolved_at", "condition_ended_at", "condition_end_reason", "repeats",
    "last_repeat_at", "status", "idempotency_key", "found_late",
)  # fmt: skip


async def _clean(env: Env) -> None:
    engine = create_async_engine(_owner_url(env.database))
    try:
        async with engine.begin() as conn:
            for table in WRITTEN:
                await conn.execute(delete(table))
    finally:
        await engine.dispose()


async def _result(env: Env) -> dict[str, Any]:
    media = await _rows(env, t.incident_media)
    assert all((env.media / m.path).is_file() for m in media)
    zones = await _rows(env, t.zone_state_periods)
    health = await _rows(env, t.camera_health_periods)
    samples = await _rows(env, t.zone_samples)
    return {
        "alerts": sorted(tuple(getattr(i, c) for c in COLUMNS) for i in await _rows(env, t.incidents)),
        "pictures": sorted(m.kind for m in media if m.kind == "snapshot"),
        "zones": _joined([(z.started_at, z.ended_at, z.state) for z in zones]),
        "health": _joined([(h.started_at, h.ended_at, h.reason) for h in health]),
        "counts": {(s.ts, s.count) for s in samples if s.ts.microsecond == 0 and s.ts.second % 10 == 0},
    }


def _joined(rows: list[tuple[Any, Any, Any]]) -> list[tuple[Any, Any, Any]]:
    """Periods in time order; two that touch with the same value are one."""
    out: list[tuple[Any, Any, Any]] = []
    for start, end, value in sorted(rows, key=lambda r: r[0]):
        if start == end:
            continue
        if out and out[-1][1] == start and out[-1][2] == value:
            out[-1] = (out[-1][0], end, value)
        else:
            out.append((start, end, value))
    return out


def _run(env: Env, cut_after: int | None) -> tuple[dict[str, Any], int]:
    asyncio.run(_clean(env))
    asyncio.run(_switch_off_and_on(env))
    starts = 0
    while True:
        starts += 1
        assert starts < 60, "no progress between two starts"
        try:
            asyncio.run(_catch_up(env, cut_after))
            return asyncio.run(_result(env)), starts
        except asyncio.CancelledError:
            continue


def test_cut_off_after_every_piece_gives_the_same_result(env: Env, monkeypatch: pytest.MonkeyPatch) -> None:
    video = ScriptVideo([(0.0, OFF)], PEOPLE)
    monkeypatch.setattr(service, "video_sources", lambda config, setup: [video])
    whole, once = _run(env, None)
    # The rest comes after the save; the warm-up takes up to 2 rests, so each start checks one new piece.
    cut, starts = _run(env, 4)
    assert once == 1 and starts > 6

    (alert,) = whole["alerts"]
    named = dict(zip(COLUMNS, alert, strict=True))
    assert at(120) <= named["opened_at"] <= at(135)  # still going on over many pieces
    assert at(500) <= named["condition_ended_at"] <= at(510)
    assert named["repeats"] == 1, "gone again inside the quiet time"
    assert cut["alerts"] == whole["alerts"]
    assert cut["pictures"] == whole["pictures"] == ["snapshot"]
    assert cut["zones"] == whole["zones"] and cut["health"] == whole["health"]
    assert whole["zones"][1][0] == at(GONE)
    (job,) = asyncio.run(_rows(env, t.catchup_jobs))
    assert (job.status, job.found, job.resume) == ("done", 1, None)


def test_an_alert_going_on_is_kept_with_the_progress(env: Env, monkeypatch: pytest.MonkeyPatch) -> None:
    video = ScriptVideo([(0.0, OFF)], [(0.0, 95.0)])  # nobody comes back: the alert lasts to the end
    monkeypatch.setattr(service, "video_sources", lambda config, setup: [video])
    asyncio.run(_clean(env))
    asyncio.run(_switch_off_and_on(env))
    with pytest.raises(asyncio.CancelledError):
        asyncio.run(_catch_up(env, 10))
    (job,) = asyncio.run(_rows(env, t.catchup_jobs))
    assert job.done_to >= at(540), "progress is saved in the middle of an alert"
    assert asyncio.run(_rows(env, t.incidents)) == []  # not over yet

    asyncio.run(_catch_up(env, None))
    (found,) = asyncio.run(_rows(env, t.incidents))
    assert at(120) <= found.opened_at <= at(135)
    assert (found.condition_ended_at, found.condition_end_reason) == (at(OFF), "unknown")
