"""Deletes training pictures older than `training.keep_days` (D48), while the API is up.

Runs once at start and then every hour, so a PC that is switched off at night still cleans up.
Files go first, then the rows, with one audit summary entry per run that deleted anything.
"""

from __future__ import annotations

import asyncio
import contextlib
import logging
import uuid
from datetime import datetime

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from backend.app.core.config import get_settings
from backend.app.core.security import utcnow
from backend.app.modules.logs import service as audit
from backend.app.modules.settings import repository as settings_repository
from backend.app.modules.training import repository, service

logger = logging.getLogger(__name__)

CLEANUP_EVERY_SECONDS = 3600
SYSTEM = "system"


def _remove(rel: str) -> None:
    path = (service.root() / rel).resolve()
    if path.is_relative_to(service.root()):
        path.unlink(missing_ok=True)
        with contextlib.suppress(OSError):  # the folder still has pictures, or is gone already
            path.parent.rmdir()


async def cleanup(session: AsyncSession, site_id: uuid.UUID, now: datetime) -> int:
    """Delete samples older than the keep time: files, rows (marks go with them) and one audit entry."""
    days = await service.keep_days(session, site_id)
    old = await repository.samples_before(session, site_id, service.older_than(now, days))
    if not old:
        return 0
    for row in old:
        await asyncio.to_thread(_remove, row.path)
    await repository.delete_samples(session, [r.id for r in old])
    await audit.record(
        session,
        action="training_sample.cleanup",
        entity_type=service.SAMPLE,
        actor_label=SYSTEM,
        site_id=site_id,
        new_value={"deleted": len(old), "keep_days": days},
    )
    return len(old)


async def cleanup_once(factory: async_sessionmaker[AsyncSession]) -> int:
    async with factory() as session:
        site_id = await settings_repository.first_site_id(session)
        if site_id is None:
            return 0
        deleted = await cleanup(session, site_id, utcnow())
        await session.commit()
    if deleted:
        logger.info("training pictures deleted after their keep time: %d", deleted)
    return deleted


class TrainingCleanup:
    def __init__(self, database: str | None = None) -> None:
        self._database = database
        self._task: asyncio.Task[None] | None = None

    async def start(self) -> None:
        self._task = asyncio.create_task(self._run(), name="training-cleanup")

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
                    await cleanup_once(factory)
                except Exception as exc:
                    logger.warning("training cleanup failed (%s)", type(exc).__name__)
                await asyncio.sleep(CLEANUP_EVERY_SECONDS)
        finally:
            await engine.dispose()
