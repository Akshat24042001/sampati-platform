"""Test helper: run a scenario against the real app, wired to a migrated throwaway database."""

from __future__ import annotations

import asyncio
import socket
import uuid
from collections.abc import AsyncIterator, Awaitable, Callable
from dataclasses import dataclass

import uvicorn
from fastapi import FastAPI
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


def _build_app(db_name: str, factory: async_sessionmaker[AsyncSession]) -> FastAPI:
    async def override() -> AsyncIterator[AsyncSession]:
        async with factory() as session:
            try:
                yield session
                await session.commit()
            except BaseException:
                await session.rollback()
                raise

    app = create_app(live_database=db_name)
    app.dependency_overrides[db_session] = override
    return app


def run(db_name: str, scenario: Callable[[Env], Awaitable[None]]) -> None:
    async def main() -> None:
        engine = create_async_engine(get_settings().database_url(database=db_name))
        factory = async_sessionmaker(engine, expire_on_commit=False)
        app = _build_app(db_name, factory)
        # https base so the Secure refresh cookie is sent back, as a browser would
        async with AsyncClient(transport=ASGITransport(app=app), base_url="https://test") as client:
            await scenario(Env(client, factory))
        await engine.dispose()

    asyncio.run(main())


def _free_port() -> int:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


def run_http(db_name: str, scenario: Callable[[Env], Awaitable[None]], log_level: str = "warning") -> None:
    """Like `run`, but through a real uvicorn server on a free local port, with the app lifespan.

    Needed for streams: the in-process transport only returns once the response has ended.
    """

    async def main() -> None:
        engine = create_async_engine(get_settings().database_url(database=db_name))
        factory = async_sessionmaker(engine, expire_on_commit=False)
        port = _free_port()
        config = uvicorn.Config(
            _build_app(db_name, factory),
            host="127.0.0.1",
            port=port,
            log_level=log_level,
            timeout_graceful_shutdown=2,
        )
        server = uvicorn.Server(config)
        serving = asyncio.create_task(server.serve())
        while not server.started:
            await asyncio.sleep(0.05)
        try:
            async with AsyncClient(base_url=f"http://127.0.0.1:{port}", timeout=10) as client:
                await scenario(Env(client, factory))
        finally:
            server.should_exit = True
            await serving
            await engine.dispose()

    asyncio.run(main())
