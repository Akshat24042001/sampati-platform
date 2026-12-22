"""Read the kit items, the ppe.* settings and the "Test now" requests; write test results (D38).

Tables are reflected, as in `vision.setup_reader`, so `vision` never imports `backend`.
"""

from __future__ import annotations

import uuid
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import MetaData, Table, select, update
from sqlalchemy.ext.asyncio import AsyncEngine

from vision.ppe.items import (
    DEFAULT_CHECK_SECONDS,
    DEFAULT_MAX_PEOPLE,
    DEFAULT_MIN_SCORE,
    BodyArea,
    PpeItem,
    PpeSettings,
)
from vision.setup_reader import SettingRow, pick_setting

TABLES = ("ppe_items", "ppe_tests", "setting_values")
KEY_CHECK = "ppe.check_seconds"
KEY_SCORE = "ppe.min_score"
KEY_PEOPLE = "ppe.max_people_per_check"
PENDING = "pending"
DONE = "done"
FAILED = "failed"


@dataclass(frozen=True)
class TestRequest:
    __test__ = False  # not a pytest test class

    test_id: uuid.UUID
    camera_id: uuid.UUID
    item_ids: tuple[str, ...]
    created_at: datetime


def ppe_settings(rows: Sequence[SettingRow]) -> PpeSettings:
    return PpeSettings(
        check_seconds=float(pick_setting(rows, KEY_CHECK, DEFAULT_CHECK_SECONDS)),
        min_score=float(pick_setting(rows, KEY_SCORE, DEFAULT_MIN_SCORE)),
        max_people=int(pick_setting(rows, KEY_PEOPLE, DEFAULT_MAX_PEOPLE)),
    )


def item_of(row: Any) -> PpeItem:
    return PpeItem(str(row.id), row.name, row.words, BodyArea(row.body_area), bool(row.enabled))


class PpeReader:
    def __init__(self, engine: AsyncEngine) -> None:
        self._engine = engine
        self._tables: dict[str, Table] = {}

    async def connect(self) -> None:
        metadata = MetaData()
        async with self._engine.connect() as conn:
            await conn.run_sync(lambda c: metadata.reflect(c, only=list(TABLES)))
        self._tables = dict(metadata.tables)

    async def load(self, site_id: uuid.UUID) -> tuple[list[PpeItem], PpeSettings]:
        items, sv = self._tables["ppe_items"], self._tables["setting_values"]
        async with self._engine.connect() as conn:
            rows = (
                await conn.execute(select(items).where(items.c.site_id == site_id).order_by(items.c.name))
            ).all()
            settings = (
                await conn.execute(
                    select(sv.c.key, sv.c.level, sv.c.target_id, sv.c.value).where(
                        sv.c.site_id == site_id, sv.c.key.in_((KEY_CHECK, KEY_SCORE, KEY_PEOPLE))
                    )
                )
            ).all()
        found = [SettingRow(r.key, r.level, r.target_id, r.value) for r in settings]
        return [item_of(r) for r in rows], ppe_settings(found)

    async def pending_tests(self, site_id: uuid.UUID) -> list[TestRequest]:
        tests = self._tables["ppe_tests"]
        query = (
            select(tests.c.id, tests.c.camera_id, tests.c.item_ids, tests.c.created_at)
            .where(tests.c.site_id == site_id, tests.c.status == PENDING)
            .order_by(tests.c.created_at)
        )
        async with self._engine.connect() as conn:
            rows = (await conn.execute(query)).all()
        return [TestRequest(r.id, r.camera_id, tuple(str(i) for i in r.item_ids), r.created_at) for r in rows]

    async def finish_test(
        self, test_id: uuid.UUID, ok: bool, message: str | None, result: dict[str, Any] | None
    ) -> None:
        tests = self._tables["ppe_tests"]
        values = {
            "status": DONE if ok else FAILED,
            "message": message,
            "result": result,
            "finished_at": datetime.now(UTC),
        }
        async with self._engine.begin() as conn:
            await conn.execute(update(tests).where(tests.c.id == test_id).values(**values))
