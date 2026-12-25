"""catchup_jobs: note each gap before the live cameras start, then hand them out newest first (D53)."""

from __future__ import annotations

import uuid
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy import and_, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncConnection, AsyncEngine

from contracts.db import tables as t
from contracts.vision import HealthReason, ZoneState
from vision.catchup.plan import Gap, find_gaps
from vision.catchup.store import upsert_periods
from vision.store import ACTOR


@dataclass(frozen=True, slots=True)
class Job:
    id: uuid.UUID
    camera_id: uuid.UUID
    gap_start: datetime
    gap_end: datetime
    done_to: datetime
    no_video_seconds: int
    found: int
    resume: dict[str, Any] | None = None  # what was going on at done_to (vision/catchup/resume.py)


def _audit(site_id: uuid.UUID, action: str, job_id: uuid.UUID, value: dict[str, Any]) -> dict[str, Any]:
    return {
        "id": uuid.uuid4(),
        "site_id": site_id,
        "actor_label": ACTOR,
        "action": action,
        "entity_type": "catchup_job",
        "entity_id": str(job_id),
        "new_value": value,
    }


class JobStore:
    def __init__(self, engine: AsyncEngine, site_id: uuid.UUID) -> None:
        self._engine = engine
        self._site = site_id

    async def note_gaps(
        self, zones: dict[uuid.UUID, list[uuid.UUID]], now: datetime, min_gap_seconds: float
    ) -> list[Gap]:
        """Write each gap as Unknown and queue its job. `zones` maps a camera to the zones it owns.

        Runs before any live frame, because the first live frame moves the watermark. Without it, a zone
        that was Empty when the PC went off would read as Empty for the whole gap.
        """
        marks = t.vision_watermarks
        async with self._engine.begin() as conn:
            rows = await conn.execute(
                select(marks.c.camera_id, marks.c.last_ts).where(marks.c.site_id == self._site)
            )
            seen = {r.camera_id: r.last_ts for r in rows.all() if r.camera_id in zones}
            gaps = find_gaps(seen, now, min_gap_seconds)
            for gap in gaps:
                await self._blank(conn, gap, zones[gap.camera_id])
                await self._queue(conn, gap)
        return gaps

    async def _blank(self, conn: AsyncConnection, gap: Gap, zones: Sequence[uuid.UUID]) -> None:
        off: dict[str, Any] = {"healthy": False, "reason": HealthReason.SYSTEM_OFF.value}
        unknown: dict[str, Any] = {"state": ZoneState.UNKNOWN.value}
        wanted = [(t.camera_health_periods, "camera_id", gap.camera_id, off)]
        wanted += [(t.zone_state_periods, "zone_key", z, unknown) for z in zones]
        for table, col, key, value in wanted:
            mine = and_(table.c.site_id == self._site, table.c[col] == key, table.c.ended_at.is_(None))
            # A period opened after the last saved picture ends where it began, never before.
            await conn.execute(
                update(table).where(mine, table.c.started_at <= gap.start).values(ended_at=gap.start)
            )
            await conn.execute(update(table).where(mine).values(ended_at=table.c.started_at))
            await upsert_periods(conn, table, self._site, col, key, [(gap.start, gap.end, value)])

    async def _queue(self, conn: AsyncConnection, gap: Gap) -> None:
        values = {
            "id": uuid.uuid4(),
            "site_id": self._site,
            "camera_id": gap.camera_id,
            "gap_start": gap.start,
            "gap_end": gap.end,
            "done_to": gap.start,
        }
        stmt = insert(t.catchup_jobs).values(**values).on_conflict_do_nothing()
        new_id = (await conn.execute(stmt.returning(t.catchup_jobs.c.id))).scalar()
        if new_id is not None:
            value = {"from": gap.start.isoformat(), "to": gap.end.isoformat()}
            row = _audit(self._site, "catchup.create", new_id, value)
            await conn.execute(insert(t.audit_log).values(**row))

    async def next_job(self) -> Job | None:
        """The newest unfinished job. One left `running` belongs to an earlier run that was cut off."""
        jobs = t.catchup_jobs
        query = (
            select(jobs)
            .where(jobs.c.site_id == self._site, jobs.c.status.in_(("pending", "running")))
            .order_by(jobs.c.gap_end.desc(), jobs.c.camera_id)
            .limit(1)
        )
        async with self._engine.begin() as conn:
            row = (await conn.execute(query)).first()
            if row is None:
                return None
            await conn.execute(update(jobs).where(jobs.c.id == row.id).values(status="running"))
        return Job(
            row.id, row.camera_id, row.gap_start, row.gap_end, row.done_to, row.no_video_seconds, row.found,
            row.resume,
        )  # fmt: skip

    async def end(self, job: Job, status: str, value: dict[str, Any] | None = None) -> None:
        """Mark the job `done` or `failed`, audited in the same transaction."""
        jobs = t.catchup_jobs
        async with self._engine.begin() as conn:
            await conn.execute(
                update(jobs).where(jobs.c.id == job.id).values(status=status, finished_at=datetime.now(UTC))
            )
            row = _audit(self._site, f"catchup.{status}", job.id, value or {})
            await conn.execute(insert(t.audit_log).values(**row))


def first_moment(job: Job, max_hours: float) -> datetime:
    """Where to start looking: after what is done, and never further back than the limit."""
    return max(job.done_to, job.gap_end - timedelta(hours=max_hours))
