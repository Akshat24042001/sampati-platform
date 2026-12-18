"""The shared Core tables match the migrated database, and the database enforces the incident rules."""

from __future__ import annotations

import asyncio
import uuid

import pytest
from sqlalchemy import Table, inspect, text
from sqlalchemy.dialects.postgresql.base import PGDialect
from sqlalchemy.engine import Connection
from sqlalchemy.exc import DBAPIError, IntegrityError
from sqlalchemy.ext.asyncio import create_async_engine

from backend.app.core.config import get_settings
from backend.tests.appclient import Env, run
from backend.tests.incident_helpers import incident_values, insert_incident, site_id, vision_url
from contracts.db import tables

DIALECT = PGDialect()  # type: ignore[no-untyped-call]


def _described(conn: Connection, name: str) -> dict[str, tuple[bool, str]]:
    return {
        c["name"]: (bool(c["nullable"]), c["type"].compile(DIALECT)) for c in inspect(conn).get_columns(name)
    }


def _declared(table: Table) -> dict[str, tuple[bool, str]]:
    return {c.name: (bool(c.nullable), c.type.compile(DIALECT)) for c in table.columns}


def _compare(conn: Connection) -> None:
    for table in tables.metadata.sorted_tables:
        assert _declared(table) == _described(conn, table.name), table.name
        db_pk = inspect(conn).get_pk_constraint(table.name)["constrained_columns"]
        assert sorted(db_pk) == sorted(c.name for c in table.primary_key.columns), table.name


def test_tables_match_the_migrated_database(migrated_db: str) -> None:
    async def main() -> None:
        engine = create_async_engine(get_settings().database_url(owner=True, database=migrated_db))
        async with engine.connect() as conn:
            await conn.run_sync(_compare)
        await engine.dispose()

    asyncio.run(main())


def test_duplicate_open_incident_fails_in_the_database(migrated_db: str) -> None:
    async def scenario(env: Env) -> None:
        site = await site_id(env)
        rule, subject = uuid.uuid4(), uuid.uuid4()
        first = incident_values(site, rule_key=rule, subject_id=subject)
        assert await insert_incident(migrated_db, first) is not None
        with pytest.raises(IntegrityError):
            await insert_incident(migrated_db, incident_values(site, rule_key=rule, subject_id=subject))
        # Once resolved, the same rule and subject may open again.
        engine = create_async_engine(get_settings().database_url(owner=True, database=migrated_db))
        async with engine.begin() as conn:
            await conn.execute(
                text("UPDATE incidents SET status = 'resolved' WHERE id = :i"), {"i": first["id"]}
            )
        await engine.dispose()
        again = incident_values(site, rule_key=rule, subject_id=subject)
        assert await insert_incident(migrated_db, again) == again["id"]

    run(migrated_db, scenario)


def test_same_idempotency_key_gives_the_same_incident(migrated_db: str) -> None:
    async def scenario(env: Env) -> None:
        site = await site_id(env)
        key = f"rule:1:zone:{uuid.uuid4()}"
        first = incident_values(site, idempotency_key=key)
        assert await insert_incident(migrated_db, first) == first["id"]
        retry = incident_values(site, idempotency_key=key)
        assert await insert_incident(migrated_db, retry) is None
        engine = create_async_engine(get_settings().database_url(owner=True, database=migrated_db))
        async with engine.connect() as conn:
            rows = (
                await conn.execute(text("SELECT id FROM incidents WHERE idempotency_key = :k"), {"k": key})
            ).all()
        await engine.dispose()
        assert [r[0] for r in rows] == [first["id"]]

    run(migrated_db, scenario)


def test_vision_role_rights(migrated_db: str) -> None:
    async def main() -> None:
        engine = create_async_engine(vision_url(migrated_db))
        async with engine.connect() as conn:
            assert (await conn.execute(text("SELECT count(*) FROM zones"))).scalar() is not None
            for sql in (
                "DELETE FROM incidents",
                "SELECT count(*) FROM audit_log",
                "UPDATE zones SET name = 'x'",
            ):
                with pytest.raises(DBAPIError):
                    await conn.execute(text(sql))
                await conn.rollback()
        await engine.dispose()

    asyncio.run(main())
