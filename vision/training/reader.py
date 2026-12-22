"""Read training collections, marks and check requests; write samples and check results (D48).

Tables are reflected, as in `vision.ppe.reader`, so `vision` never imports `backend`.
"""

from __future__ import annotations

import uuid
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import MetaData, Table, func, insert, select, update
from sqlalchemy.ext.asyncio import AsyncEngine

from contracts.training import SampleBox
from vision.setup_reader import SettingRow, pick_setting
from vision.training.collector import DEFAULT_MAX_PEOPLE, SampleRow
from vision.training.window import Collection

TABLES = ("training_collections", "training_samples", "training_labels", "training_checks", "setting_values")
KEY_PEOPLE = "training.max_people_per_picture"
PENDING = "pending"
SOURCE = "camera"


@dataclass(frozen=True)
class MarkedSample:
    path: str
    box: SampleBox
    labels: dict[str, str]  # item id -> yes, no or unsure


class TrainingReader:
    def __init__(self, engine: AsyncEngine) -> None:
        self._engine = engine
        self._t: dict[str, Table] = {}

    async def connect(self) -> None:
        metadata = MetaData()
        async with self._engine.connect() as conn:
            await conn.run_sync(lambda c: metadata.reflect(c, only=list(TABLES)))
        self._t = dict(metadata.tables)

    async def open_collections(
        self, site_id: uuid.UUID, now: datetime
    ) -> tuple[list[Collection], dict[uuid.UUID, int]]:
        """Camera collections not yet ended, and the pictures each has saved."""
        c, s = self._t["training_collections"], self._t["training_samples"]
        query = select(c).where(c.c.site_id == site_id, c.c.camera_id.is_not(None), c.c.ends_at > now)
        async with self._engine.connect() as conn:
            rows = (await conn.execute(query)).all()
            ids = [r.id for r in rows]
            counts = (
                (
                    await conn.execute(
                        select(s.c.collection_id, func.count())
                        .where(s.c.collection_id.in_(ids))
                        .group_by(s.c.collection_id)
                    )
                ).all()
                if ids
                else []
            )
        found = [
            Collection(r.id, r.camera_id, r.starts_at, r.ends_at, int(r.every_seconds), int(r.max_pictures))
            for r in rows
        ]
        return found, {cid: int(n) for cid, n in counts}

    async def max_people(self, site_id: uuid.UUID) -> int:
        sv = self._t["setting_values"]
        query = select(sv.c.key, sv.c.level, sv.c.target_id, sv.c.value).where(
            sv.c.site_id == site_id, sv.c.key == KEY_PEOPLE
        )
        async with self._engine.connect() as conn:
            rows = [
                SettingRow(r.key, r.level, r.target_id, r.value) for r in (await conn.execute(query)).all()
            ]
        return int(pick_setting(rows, KEY_PEOPLE, DEFAULT_MAX_PEOPLE))

    async def add_samples(self, site_id: uuid.UUID, rows: Sequence[SampleRow]) -> None:
        if not rows:
            return
        values = [
            {
                "id": r.sample_id,
                "site_id": site_id,
                "collection_id": r.collection_id,
                "camera_id": r.camera_id,
                "taken_at": r.taken_at,
                "path": r.path,
                "box": r.box.model_dump(),
                "zone_key": r.zone_key,
                "source": SOURCE,
            }
            for r in rows
        ]
        async with self._engine.begin() as conn:
            await conn.execute(insert(self._t["training_samples"]), values)

    async def pending_checks(self, site_id: uuid.UUID) -> list[uuid.UUID]:
        t = self._t["training_checks"]
        query = select(t.c.id).where(t.c.site_id == site_id, t.c.status == PENDING).order_by(t.c.created_at)
        async with self._engine.connect() as conn:
            return [r.id for r in (await conn.execute(query)).all()]

    async def marked(self, site_id: uuid.UUID) -> list[MarkedSample]:
        s, lab = self._t["training_samples"], self._t["training_labels"]
        query = (
            select(s.c.id, s.c.path, s.c.box, lab.c.item_id, lab.c.value)
            .join(lab, lab.c.sample_id == s.c.id)
            .where(s.c.site_id == site_id)
            .order_by(s.c.id)
        )
        async with self._engine.connect() as conn:
            rows = (await conn.execute(query)).all()
        found: dict[uuid.UUID, MarkedSample] = {}
        for r in rows:
            if r.id not in found:
                found[r.id] = MarkedSample(r.path, SampleBox.model_validate(r.box), {})
            found[r.id].labels[str(r.item_id)] = r.value
        return list(found.values())

    async def finish_check(
        self, check_id: uuid.UUID, ok: bool, message: str | None, result: dict[str, Any] | None
    ) -> None:
        t = self._t["training_checks"]
        values = {"status": "done" if ok else "failed", "message": message, "result": result}
        async with self._engine.begin() as conn:
            await conn.execute(
                update(t).where(t.c.id == check_id).values(**values, finished_at=datetime.now(UTC))
            )
