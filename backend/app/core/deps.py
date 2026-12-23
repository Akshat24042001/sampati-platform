"""FastAPI dependencies shared by every module."""

from __future__ import annotations

from collections.abc import AsyncIterator
from functools import lru_cache

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from backend.app.core.database import make_engine, make_session_factory


@lru_cache
def get_session_factory() -> async_sessionmaker[AsyncSession]:
    return make_session_factory(make_engine())


async def db_session() -> AsyncIterator[AsyncSession]:
    """One session per request. Commits when the handler succeeds, rolls back when it raises.

    Routes use it with `scope="function"`, so the commit happens before the reply is sent and the
    screen's next read already sees the change.

    Tests replace this dependency to point at a throwaway database.
    """
    async with get_session_factory()() as session:
        try:
            yield session
            await session.commit()
        except BaseException:
            await session.rollback()
            raise
