"""Live camera loop: open, read, reconnect with growing waits, and mark the camera Unknown on a stall.

Blueprint 3.2, 3.3. While no frame arrives (connecting, a blocked read, or waiting to reconnect) the
runner is ticked every `tick_seconds`, so health and zones turn Unknown on time and no Empty is written.
Frames carry real wall-clock time. Camera addresses are never logged.
"""

from __future__ import annotations

import asyncio
import logging
from collections.abc import Awaitable, Callable
from typing import TypeVar

from vision.camera_runner import CameraRunner
from vision.clock import Clock
from vision.sources.base import SourceError, VideoSource

log = logging.getLogger(__name__)

TICK_SECONDS = 1.0  # how often a silent camera is re-checked (well inside the 15 s Unknown promise)
Sleep = Callable[[float], Awaitable[None]]
SourceFactory = Callable[[], VideoSource]
T = TypeVar("T")


def go2rtc_url(host: str, port: int, camera_id: str) -> str:
    """The restream address of a camera. It has no login: go2rtc alone holds the camera password (D30)."""
    return f"rtsp://{host}:{port}/{camera_id}"


class Backoff:
    """Waits that double from `first` up to `longest`; `reset` starts again."""

    def __init__(self, first: float, longest: float) -> None:
        self._first = first
        self._longest = max(first, longest)
        self._next = first

    def next(self) -> float:
        wait = self._next
        self._next = min(self._next * 2, self._longest)
        return wait

    def reset(self) -> None:
        self._next = self._first


async def run_live(
    runner: CameraRunner,
    factory: SourceFactory,
    clock: Clock,
    *,
    tick_seconds: float = TICK_SECONDS,
    sleep: Sleep = asyncio.sleep,
    stop: asyncio.Event | None = None,
) -> None:
    """Keep one camera running until `stop` is set (or forever)."""
    cam = runner.camera
    stop = stop or asyncio.Event()
    backoff = Backoff(cam.reconnect_first_wait_seconds, cam.reconnect_max_wait_seconds)

    async def blocking(fn: Callable[[], T]) -> T:
        """Run a blocking call in a thread, ticking the runner while it takes its time."""
        task = asyncio.ensure_future(asyncio.to_thread(fn))
        while not (await asyncio.wait({task}, timeout=tick_seconds))[0]:
            await runner.tick(clock.now())
        return task.result()

    async def idle(seconds: float) -> None:
        end = clock.now().timestamp() + seconds
        while not stop.is_set() and (left := end - clock.now().timestamp()) > 0:
            await sleep(min(tick_seconds, left))
            await runner.tick(clock.now())

    await runner.start()
    try:
        while not stop.is_set():
            source = factory()
            try:
                await blocking(source.open)
                while not stop.is_set() and (frame := await blocking(source.read)) is not None:
                    backoff.reset()
                    await runner.process(frame)
                log.info("camera %s: stream lost", cam.name)
            except SourceError:
                log.warning("camera %s: cannot connect", cam.name)
            finally:
                await asyncio.to_thread(source.close)
            wait = backoff.next()
            log.info("camera %s: trying again in %.0f s", cam.name, wait)
            await idle(wait)
    finally:
        await runner.finish()
