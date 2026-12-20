"""Buffer service: one task per enabled rtsp camera, plus pruning. Separate from `vision` (blueprint 3.5).

    python -m buffer.service

Reads each camera from the go2rtc restream (no login in the address). Files go to
`local/buffer/<camera id>/YYYYMMDD-HHMM.mkv`. Logging only; camera addresses are never logged.
"""

from __future__ import annotations

import asyncio
import logging
import shutil
import sys
import threading
import uuid
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path

from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import create_async_engine

from buffer.config import ServiceConfig, load_config
from buffer.prune import prune
from buffer.reader import BufferReader
from buffer.recorder import record_forever
from contracts.buffer import BufferSettings
from contracts.redact import install as install_redaction

log = logging.getLogger("buffer.service")
StartFn = Callable[[uuid.UUID, threading.Event], "asyncio.Future[None]"]


def disk_free(path: Path) -> int:
    return shutil.disk_usage(path).free


def _now() -> datetime:
    return datetime.now(UTC).astimezone()


class Workers:
    """The running recorders, one thread each, started and stopped to match the database."""

    def __init__(self) -> None:
        self._running: dict[uuid.UUID, tuple[threading.Event, asyncio.Future[None]]] = {}

    def sync(self, wanted: set[uuid.UUID], start: StartFn) -> None:
        for camera_id in set(self._running) - wanted:
            self._running.pop(camera_id)[0].set()
        for camera_id in wanted - set(self._running):
            stop = threading.Event()
            self._running[camera_id] = (stop, start(camera_id, stop))

    def stop_all(self) -> None:
        for stop, _ in self._running.values():
            stop.set()


async def run(cfg: ServiceConfig) -> None:
    engine = create_async_engine(cfg.database_url())
    reader = BufferReader(engine)
    workers = Workers()
    loop = asyncio.get_running_loop()
    cfg.root.mkdir(parents=True, exist_ok=True)
    try:
        while True:
            try:
                if not reader.ready:
                    await reader.connect()
                settings, cameras = await reader.load()
            except (OSError, SQLAlchemyError):
                log.warning("Buffer cannot reach the database, trying again")
                await asyncio.sleep(cfg.poll_seconds)
                continue

            def start(
                camera_id: uuid.UUID, stop: threading.Event, settings: BufferSettings = settings
            ) -> asyncio.Future[None]:
                return loop.run_in_executor(
                    None,
                    record_forever,
                    cfg.stream_url(str(camera_id)),
                    cfg.root,
                    str(camera_id),
                    stop,
                    _now,
                    settings,
                )

            workers.sync({c.camera_id for c in cameras}, start)
            deleted = prune(cfg.root, settings.keep_hours, settings.min_free_disk_gb, _now(), disk_free)
            if deleted:
                log.info("Buffer removed %d old files", deleted)
            await asyncio.sleep(cfg.poll_seconds)
    finally:
        workers.stop_all()
        await engine.dispose()


def main() -> int:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(message)s")
    install_redaction()
    try:
        asyncio.run(run(load_config()))
    except KeyboardInterrupt:
        log.info("Buffer stopping")
    return 0


if __name__ == "__main__":
    sys.exit(main())
