"""Background task that runs the Telegram alert rounds while the API is up (D39)."""

from __future__ import annotations

import asyncio
import logging

import httpx
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from backend.app.core.config import get_settings
from backend.app.modules.alerts import service

logger = logging.getLogger(__name__)

FAILED_ROUND_WAIT_SECONDS = 10


class AlertWorker:
    def __init__(
        self, database: str | None = None, transport: httpx.AsyncBaseTransport | None = None
    ) -> None:
        self._database = database
        self._transport = transport
        self._task: asyncio.Task[None] | None = None

    async def start(self) -> None:
        self._task = asyncio.create_task(self._run(), name="alert-worker")

    async def stop(self) -> None:
        if self._task is not None:
            self._task.cancel()
            await asyncio.gather(self._task, return_exceptions=True)
            self._task = None

    async def _run(self) -> None:
        engine = create_async_engine(get_settings().database_url(database=self._database))
        factory = async_sessionmaker(engine, expire_on_commit=False)
        try:
            while True:
                try:
                    wait = await service.run_cycle(factory, transport=self._transport)
                except Exception as exc:
                    logger.warning("alert round failed (%s)", type(exc).__name__)
                    wait = FAILED_ROUND_WAIT_SECONDS
                await asyncio.sleep(wait)
        finally:
            await engine.dispose()
