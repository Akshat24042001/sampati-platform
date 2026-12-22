"""Shared fixtures. DB tests use a throwaway database made on the dev server."""

from __future__ import annotations

import asyncio
import uuid
from collections.abc import Iterator

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import text
from sqlalchemy.engine import URL, Connection
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import create_async_engine

from backend.app.core.config import ROOT_DIR, get_settings
from backend.app.modules.cameras import restream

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


def _make_db() -> str:
    name = f"sampati_test_{uuid.uuid4().hex[:12]}"
    try:
        asyncio.run(_admin(f'CREATE DATABASE "{name}"'))
    except (OSError, SQLAlchemyError, TimeoutError) as exc:
        pytest.fail(f"Dev database is not reachable ({type(exc).__name__}). Start it with: {START_COMMAND}")
    return name


@pytest.fixture(scope="session")
def test_db_url() -> Iterator[URL]:
    """Create a throwaway database, yield its owner URL, drop it at the end."""
    name = _make_db()
    yield get_settings().database_url(owner=True, database=name)
    asyncio.run(_admin(f'DROP DATABASE "{name}" WITH (FORCE)'))


def _upgrade(connection: Connection) -> None:
    cfg = Config(str(ROOT_DIR / "backend" / "alembic.ini"))
    cfg.set_main_option("script_location", str(ROOT_DIR / "backend" / "alembic"))
    cfg.attributes["connection"] = connection
    command.upgrade(cfg, "head")


async def _migrate(url: URL) -> None:
    engine = create_async_engine(url)
    async with engine.begin() as conn:
        await conn.run_sync(_upgrade)
    await engine.dispose()


@pytest.fixture(scope="session")
def migrated_db() -> Iterator[str]:
    """A second throwaway database, migrated to head, for tests that use the API and the app role."""
    name = _make_db()
    asyncio.run(_migrate(get_settings().database_url(owner=True, database=name)))
    yield name
    asyncio.run(_admin(f'DROP DATABASE "{name}" WITH (FORCE)'))


@pytest.fixture
def fresh_db() -> Iterator[str]:
    """A migrated database for one test only, for tests that need version numbers from 1."""
    name = _make_db()
    asyncio.run(_migrate(get_settings().database_url(owner=True, database=name)))
    yield name
    asyncio.run(_admin(f'DROP DATABASE "{name}" WITH (FORCE)'))


@pytest.fixture(autouse=True)
def _no_real_go2rtc(monkeypatch: pytest.MonkeyPatch) -> None:
    """Tests never reach the go2rtc that may be running on this machine."""
    monkeypatch.setattr(restream, "API", "127.0.0.1:9")
