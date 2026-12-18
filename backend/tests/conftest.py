"""Shared fixtures. DB tests use a throwaway database made on the dev server."""

from __future__ import annotations

import asyncio
import uuid
from collections.abc import Iterator

import pytest
from sqlalchemy import text
from sqlalchemy.engine import URL
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import create_async_engine

from backend.app.core.config import get_settings

START_COMMAND = (
    ".venv/Scripts/python tools/dev_env.py && "
    "docker compose -f infra/compose.dev.yml --env-file local/dev.env up -d"
)


async def _admin(sql: str) -> None:
    engine = create_async_engine(
        get_settings().database_url(owner=True, database="postgres"),
        isolation_level="AUTOCOMMIT",
        connect_args={"timeout": 5},
    )
    try:
        async with engine.connect() as conn:
            await conn.execute(text(sql))
    finally:
        await engine.dispose()


@pytest.fixture(scope="session")
def test_db_url() -> Iterator[URL]:
    """Create a throwaway database, yield its owner URL, drop it at the end."""
    name = f"sampati_test_{uuid.uuid4().hex[:12]}"
    try:
        asyncio.run(_admin(f'CREATE DATABASE "{name}"'))
    except (OSError, SQLAlchemyError, TimeoutError) as exc:
        pytest.fail(f"Dev database is not reachable ({type(exc).__name__}). Start it with: {START_COMMAND}")
    yield get_settings().database_url(owner=True, database=name)
    asyncio.run(_admin(f'DROP DATABASE "{name}" WITH (FORCE)'))
