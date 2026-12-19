"""A camera that plays, stalls, drops and comes back, driven on a fake clock (P3-03).

Shared by the in-memory test (`test_live_loop.py`) and the database test (`tests/test_live_stall.py`).
"""

from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from datetime import datetime, timedelta

from vision.camera_runner import CameraRunner
from vision.clock import FakeClock
from vision.live_loop import run_live
from vision.sources.base import Frame, VideoSource
from vision.sources.fake import StallingSource, make_frame

CHECKS = 2
PLAY_SECONDS = 30
STALL_SECONDS = 45
UNKNOWN_DEADLINE_SECONDS = 15
RECOVER_PLAY_SECONDS = 20
FAKE_STEP_SECONDS = 0.5  # fake time that passes in each real pause of the ticker
REAL_PAUSE_SECONDS = 0.005
SETTLE_SECONDS = 0.15


@dataclass
class Timeline:
    last_frame: datetime | None = None
    waits: list[float] = field(default_factory=list)  # reconnect waits seen by the sleep stub
    deadline_ok: bool = False


def frames(camera_id: str, start: datetime, seconds: int) -> list[Frame]:
    """Two frames a second; the picture changes each frame so the camera never looks frozen."""
    return [
        make_frame(camera_id, i, start + timedelta(seconds=i / CHECKS), value=100 + (i % 2) * 40)
        for i in range(seconds * CHECKS)
    ]


async def stall_and_recover(
    runner: CameraRunner,
    clock: FakeClock,
    on_deadline: Callable[[datetime], Awaitable[None]],
) -> Timeline:
    """Play 30 s, stall 45 s (a read that never returns), drop, reconnect, play 20 s.

    `on_deadline(last_frame)` runs once the fake clock is 15 s past the last frame, so the caller can
    check what was written by then.
    """
    cam_id = str(runner.camera.camera_id)
    line = Timeline()
    start = clock.now()
    first = StallingSource(frames(cam_id, start, PLAY_SECONDS), on_frame=lambda f: clock.set(f.meta.ts))
    line.last_frame = first_last = start + timedelta(seconds=(PLAY_SECONDS * CHECKS - 1) / CHECKS)
    made: list[VideoSource] = []

    def factory() -> VideoSource:
        if not made:
            made.append(first)
            return first
        second = StallingSource(
            frames(cam_id, clock.now() + timedelta(seconds=1), RECOVER_PLAY_SECONDS),
            on_frame=lambda f: clock.set(f.meta.ts),
        )
        made.append(second)
        return second

    async def sleep(seconds: float) -> None:
        line.waits.append(seconds)
        clock.advance(seconds)
        await asyncio.sleep(0)

    stop = asyncio.Event()
    task = asyncio.create_task(run_live(runner, factory, clock, tick_seconds=0.01, sleep=sleep, stop=stop))
    while runner.frames < PLAY_SECONDS * CHECKS:
        await asyncio.sleep(0.01)
    # The stall: the source blocks. Fake time passes; the runner is ticked in between.
    while clock.now() < first_last + timedelta(seconds=STALL_SECONDS):
        await asyncio.sleep(REAL_PAUSE_SECONDS)
        clock.advance(FAKE_STEP_SECONDS)
        if not line.deadline_ok and clock.now() >= first_last + timedelta(seconds=UNKNOWN_DEADLINE_SECONDS):
            await asyncio.sleep(SETTLE_SECONDS)
            await on_deadline(first_last)
            line.deadline_ok = True
    first.release()  # the read gives up: stream lost
    while len(made) < 2 or runner.frames < (PLAY_SECONDS + RECOVER_PLAY_SECONDS) * CHECKS:
        await asyncio.sleep(0.01)
    stop.set()
    made[-1].close()
    await asyncio.wait_for(task, timeout=5)
    return line
