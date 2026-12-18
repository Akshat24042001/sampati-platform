"""Async Alembic environment. Runs as the owner role."""

from __future__ import annotations

import asyncio
from logging.config import fileConfig

from alembic import context
from sqlalchemy.engine import Connection

from backend.app.core import models_registry  # noqa: F401
from backend.app.core.config import get_settings
from backend.app.core.database import Base, make_engine

target_metadata = Base.metadata

if context.config.config_file_name is not None:
    fileConfig(context.config.config_file_name, disable_existing_loggers=False)


def _do_run(connection: Connection) -> None:
    context.configure(connection=connection, target_metadata=target_metadata)
    with context.begin_transaction():
        context.run_migrations()


async def run_async() -> None:
    engine = make_engine(get_settings().database_url(owner=True))
    async with engine.connect() as connection:
        await connection.run_sync(_do_run)
    await engine.dispose()


def run_migrations() -> None:
    """Use a connection from the caller (tests) when given, else make our own."""
    existing = context.config.attributes.get("connection")
    if existing is not None:
        _do_run(existing)
    else:
        asyncio.run(run_async())


run_migrations()
