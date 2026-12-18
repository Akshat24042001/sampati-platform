"""Test helper: run a scenario against the real app, wired to a migrated throwaway database."""

from __future__ import annotations

import asyncio
import uuid
from collections.abc import AsyncIterator, Awaitable, Callable
from dataclasses import dataclass

from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from backend.app.core.config import get_settings
from backend.app.core.deps import db_session
from backend.app.main import create_app
from backend.app.modules.access import service

PASSWORD = "correct horse battery staple"


@dataclass
class Env:
    client: AsyncClient
    factory: async_sessionmaker[AsyncSession]

    async def make_user(self, role: str, password: str = PASSWORD) -> str:
        name = f"{role.lower()}-{uuid.uuid4().hex[:8]}"
        async with self.factory() as session:
            await service.create_user(session, name, password, role, actor_label="test")
            await session.commit()
        return name

    async def login(self, username: str, password: str = PASSWORD) -> tuple[int, str | None]:
        r = await self.client.post("/api/v1/auth/login", json={"username": username, "password": password})
        data = r.json()["data"]
        return r.status_code, data["access_token"] if data else None


def run(db_name: str, scenario: Callable[[Env], Awaitable[None]]) -> None:
    async def main() -> None:
        engine = create_async_engine(get_settings().database_url(database=db_name))
        factory = async_sessionmaker(engine, expire_on_commit=False)

        async def override() -> AsyncIterator[AsyncSession]:
            async with factory() as session:
                try:
                    yield session
                    await session.commit()
                except BaseException:
                    await session.rollback()
                    raise

        app = create_app()
        app.dependency_overrides[db_session] = override
        # https base so the Secure refresh cookie is sent back, as a browser would
        async with AsyncClient(transport=ASGITransport(app=app), base_url="https://test") as client:
            await scenario(Env(client, factory))
        await engine.dispose()

    asyncio.run(main())
