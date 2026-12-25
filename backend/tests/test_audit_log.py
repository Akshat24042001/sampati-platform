"""audit_log is insert-and-read only for the app role; the service writes in the caller's transaction."""

from __future__ import annotations

import pytest
from sqlalchemy import delete, func, select, update
from sqlalchemy.exc import DBAPIError

from backend.app.core.paging import PageParams
from backend.app.modules.logs import service
from backend.app.modules.logs.models import AuditLog
from backend.app.modules.logs.schemas import AuditFilter
from backend.tests.appclient import Env, run


def test_app_role_can_insert_and_read_but_not_update_or_delete(migrated_db: str) -> None:
    async def scenario(env: Env) -> None:
        async with env.factory() as session:
            entry = await service.record(
                session, action="test.add", entity_type="thing", actor_label="tester", new_value={"a": 1}
            )
            await session.commit()
        async with env.factory() as session:
            rows, total = await service.list_entries(
                session, PageParams(1, 10), AuditFilter(action="test.add")
            )
            assert total == 1
            assert rows[0].id == entry.id
        async with env.factory() as session:
            with pytest.raises(DBAPIError, match="permission denied"):
                await session.execute(update(AuditLog).values(action="changed"))
        async with env.factory() as session:
            with pytest.raises(DBAPIError, match="permission denied"):
                await session.execute(delete(AuditLog))

    run(migrated_db, scenario)


def test_audit_row_rolls_back_with_the_change(migrated_db: str) -> None:
    async def scenario(env: Env) -> None:
        async with env.factory() as session:
            await service.record(session, action="test.rollback", entity_type="thing", actor_label="tester")
            await session.rollback()
        async with env.factory() as session:
            count = await session.scalar(
                select(func.count()).select_from(AuditLog).where(AuditLog.action == "test.rollback")
            )
            assert count == 0

    run(migrated_db, scenario)
