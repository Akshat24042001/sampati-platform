"""Holds what a catch-up finds in memory and saves it in one transaction (D53).

The live store keeps "now" (open periods, open incidents, the watermark) and must not be touched by the
past. Here every period is closed, every incident is already over, and all of it is saved together with
the job's progress, so a restart in the middle neither loses nor doubles anything.
"""

from __future__ import annotations

import uuid
from collections.abc import Sequence
from datetime import datetime
from pathlib import Path
from typing import Any

from sqlalchemy import Table, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncConnection, AsyncEngine

from contracts.db import tables as t
from contracts.vision import HealthReason, ZoneState
from vision.catchup.found import Found, dump_found, load_found
from vision.rules.engine import END_UNKNOWN
from vision.store import ACTOR, KIND_SNAPSHOT, REASON_AUTO, STATUS_RESOLVED, audit_row, strip_rows
from vision.strip import StripPicture

ZoneKeyed = dict[uuid.UUID, list[tuple[datetime, str]]]
INSERT_BATCH = 500


def periods(changes: Sequence[tuple[datetime, Any]], end: datetime) -> list[tuple[datetime, datetime, Any]]:
    """(start, end, value) for each change; the last one runs to `end`. Empty ones are left out."""
    stops = [c[0] for c in changes[1:]] + [end]
    return [(ts, stop, value) for (ts, value), stop in zip(changes, stops, strict=True) if stop > ts]


class CatchupStore:
    """Has the same methods as `Store`, as far as `CameraRunner` calls them."""

    def __init__(self, engine: AsyncEngine, site_id: uuid.UUID, camera_id: uuid.UUID, media: Path) -> None:
        self._engine = engine
        self._site = site_id
        self._camera = camera_id
        self._media = media
        self._zones: ZoneKeyed = {}
        self._health: list[tuple[datetime, tuple[bool, str | None]]] = []
        self._samples: list[dict[str, Any]] = []
        self._found: list[Found] = []
        self._open: dict[tuple[str, str], Found] = {}
        self._newest: dict[tuple[str, str], Found] = {}
        self.found = 0

    def begin(
        self,
        ts: datetime,
        zones: Sequence[uuid.UUID],
        resume: dict[str, Any] | None = None,
        *,
        same: bool = True,
    ) -> None:
        """Unknown from the very start of the work, or as it was at `ts` when carrying on (`same`).
        The first saved picture comes a moment later, and the noted gap is replaced only by a period that
        starts exactly where it does."""
        off = [False, HealthReason.SYSTEM_OFF.value]
        saved = resume or {"zones": {}, "health": off, "alerts": []}
        if not same:
            saved = {**saved, "zones": {}, "health": off}
        unknown = ZoneState.UNKNOWN.value
        self._zones = {zone: [(ts, saved["zones"].get(str(zone), unknown))] for zone in zones}
        self._health = [(ts, (saved["health"][0], saved["health"][1]))]
        for item in saved["alerts"]:
            found = load_found(item)
            self._newest[found.key] = found
            if not found.saved:
                self._found.append(found)
                self._open[found.key] = found

    def resume(self, rules: list[dict[str, Any]]) -> dict[str, Any]:
        """Everything needed to go on from the last moment given, as plain JSON."""
        for found in self._newest.values():
            found.noted = True
        return {
            "rules": rules,
            "zones": {str(zone): changes[-1][1] for zone, changes in self._zones.items() if changes},
            "health": list(self._health[-1][1]),
            "alerts": [dump_found(f, saved=f.key not in self._open) for f in self._newest.values()],
        }

    def keep_open(self, going: set[tuple[str, str]], ts: datetime) -> None:
        """Close what cannot go on because its rule changed or time was skipped: not known after `ts`."""
        for key in [k for k in self._open if k not in going]:
            self._stop(self._open.pop(key), ts)

    async def open_incidents(self) -> set[tuple[str, str]]:
        return set()

    async def watermark(self, camera_id: uuid.UUID, ts: datetime) -> None:
        """The live watermark belongs to the live loop."""

    async def foot_points(self, *args: Any) -> None:
        """Recent positions only; the past adds nothing."""

    async def zone_sample(self, zone_key: uuid.UUID, ts: datetime, count: int | None, state: str) -> None:
        self._samples.append(
            {"site_id": self._site, "zone_key": zone_key, "ts": ts, "count": count, "state": state}
        )

    async def zone_state(self, zone_key: uuid.UUID, ts: datetime, state: str) -> bool:
        changes = self._zones.setdefault(zone_key, [])
        if changes and changes[-1][1] == state:
            return False
        changes.append((ts, state))
        return True

    async def camera_health(
        self, camera_id: uuid.UUID, ts: datetime, healthy: bool, reason: str | None
    ) -> bool:
        if self._health and self._health[-1][1] == (healthy, reason):
            return False
        self._health.append((ts, (healthy, reason)))
        return True

    async def create_incident(
        self, row: dict[str, Any], snapshot_path: str | None = None, strip: Sequence[StripPicture] = ()
    ) -> uuid.UUID | None:
        found = Found({**row, "found_late": True}, snapshot_path, list(strip))
        self._found.append(found)
        self._open[found.key] = found
        self._newest[found.key] = found
        return uuid.UUID(str(row["id"]))

    async def add_repeat(self, rule_key: str, subject_id: str, ts: datetime) -> None:
        found = self._newest.get((str(uuid.UUID(rule_key)), str(uuid.UUID(subject_id))))
        if found is not None:
            found.row["repeats"] = found.row.get("repeats", 0) + 1
            found.row["last_repeat_at"] = ts
            found.changed = True

    async def condition_end(self, rule_key: str, subject_id: str, ended_at: datetime, reason: str) -> None:
        found = self._open.get((rule_key, subject_id))
        if found is not None and "condition_ended_at" not in found.row:
            found.row.update(condition_ended_at=ended_at, condition_end_reason=reason)

    async def resolve_open(self, rule_key: str, subject_id: str, ts: datetime) -> None:
        found = self._open.pop((rule_key, subject_id), None)
        if found is not None:
            self._close(found, ts)

    @staticmethod
    def _close(found: Found, ts: datetime) -> None:
        found.row.update(
            status=STATUS_RESOLVED, resolved_by=ACTOR, resolved_at=ts, resolved_reason=REASON_AUTO
        )

    def finish(self, end: datetime) -> None:
        """The gap is over. What still went on then is closed as "not known after this time"."""
        self.keep_open(set(), end)

    def _stop(self, found: Found, ts: datetime) -> None:
        if "condition_ended_at" not in found.row:
            found.row.update(condition_ended_at=ts, condition_end_reason=END_UNKNOWN)
        self._close(found, ts)

    def discard(self) -> None:
        """The work stopped before it was saved and will be done again: remove its pictures."""
        for found in [f for f in self._found if not f.noted]:
            for rel in (found.snapshot, *(p.path for p in found.strip)):
                if rel is not None:
                    (self._media / rel).unlink(missing_ok=True)
        self._found = []

    async def save(self, job_id: uuid.UUID, done_to: datetime, gap_end: datetime, **job: Any) -> None:
        """Everything up to `done_to`, the rest of the gap as Unknown, and the progress, all or nothing."""
        dropped: list[str] = []
        async with self._engine.begin() as conn:
            await self._save_periods(conn, done_to, gap_end)
            for at in range(0, len(self._samples), INSERT_BATCH):
                rows = self._samples[at : at + INSERT_BATCH]
                await conn.execute(insert(t.zone_samples).values(rows).on_conflict_do_nothing())
            for found in [f for f in self._newest.values() if f.saved and f.changed]:
                await self._save_repeats(conn, found)
            over = [f for f in self._found if self._open.get(f.key) is not f]
            for found in over:
                if await self._save_incident(conn, found):
                    self.found += 1
                else:
                    dropped += [p for p in (found.snapshot, *(s.path for s in found.strip)) if p]
            jobs = t.catchup_jobs
            values = {"done_to": done_to, "found": self.found, **job}
            await conn.execute(update(jobs).where(jobs.c.id == job_id).values(**values))
        for rel in dropped:  # the alert was already saved by an earlier run of this job
            (self._media / rel).unlink(missing_ok=True)
        for found in over:
            found.saved = True
        for found in self._newest.values():
            found.changed = False
        self._samples, self._found = [], list(self._open.values())
        self._zones = {k: [(done_to, v[-1][1])] for k, v in self._zones.items() if v}
        self._health = [(done_to, self._health[-1][1])] if self._health else []

    async def _save_periods(self, conn: AsyncConnection, done_to: datetime, gap_end: datetime) -> None:
        rest = [(done_to, gap_end)] if done_to < gap_end else []
        for zone_key, changes in self._zones.items():
            rows = [(a, b, {"state": v}) for a, b, v in periods(changes, done_to)]
            rows += [(a, b, {"state": ZoneState.UNKNOWN.value}) for a, b in rest]
            await upsert_periods(conn, t.zone_state_periods, self._site, "zone_key", zone_key, rows)
        health = [(a, b, {"healthy": v[0], "reason": v[1]}) for a, b, v in periods(self._health, done_to)]
        off = {"healthy": False, "reason": HealthReason.SYSTEM_OFF.value}
        health += [(a, b, off) for a, b in rest]
        await upsert_periods(conn, t.camera_health_periods, self._site, "camera_id", self._camera, health)

    async def _save_repeats(self, conn: AsyncConnection, found: Found) -> None:
        """An alert saved earlier happened again inside its quiet time (D45)."""
        value = {k: found.row[k] for k in ("repeats", "last_repeat_at")}
        await conn.execute(update(t.incidents).where(t.incidents.c.id == found.row["id"]).values(**value))
        told = {"repeats": value["repeats"], "at": value["last_repeat_at"].isoformat()}
        audit = audit_row(self._site, "incident.repeat", found.row["id"], told)
        await conn.execute(insert(t.audit_log).values(**audit))

    async def _save_incident(self, conn: AsyncConnection, found: Found) -> bool:
        stmt = insert(t.incidents).values(**found.row).on_conflict_do_nothing().returning(t.incidents.c.id)
        new_id = (await conn.execute(stmt)).scalar()
        if new_id is None:
            return False
        value: dict[str, Any] = {"status": found.row["status"], "key": found.row["idempotency_key"]}
        value["found_late"] = True
        if found.snapshot is not None:
            value["snapshot"] = found.snapshot
            media = {"incident_id": new_id, "kind": KIND_SNAPSHOT, "path": found.snapshot}
            await conn.execute(insert(t.incident_media).values(**media))
        if found.strip:
            value["strip"] = [p.path for p in found.strip]
            await conn.execute(insert(t.incident_media).values(strip_rows(new_id, found.strip)))
        audit = audit_row(self._site, "incident.create", new_id, value)
        await conn.execute(insert(t.audit_log).values(**audit))
        return True


async def upsert_periods(
    conn: AsyncConnection,
    table: Table,
    site_id: uuid.UUID,
    key_col: str,
    key: uuid.UUID,
    rows: Sequence[tuple[datetime, datetime, dict[str, Any]]],
) -> None:
    """Write closed periods. One that starts at the same moment is replaced: that is how the Unknown
    stretch of a gap gives way to what the saved video showed (vision may not delete rows)."""
    for start, end, value in rows:
        stmt = insert(table).values(
            {"site_id": site_id, key_col: key, "started_at": start, "ended_at": end, **value}
        )
        wanted = {name: stmt.excluded[name] for name in ("ended_at", *value)}
        index = [table.c.site_id, table.c[key_col], table.c.started_at]
        await conn.execute(stmt.on_conflict_do_update(index_elements=index, set_=wanted))
