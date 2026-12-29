"""Writes of the vision service, as SQLAlchemy Core with the vision role (D26, blueprint 6, 8).

Pure builders (`idempotency_key`, `explanation_payload`, `incident_row`, `audit_row`) make the rows;
`Store` sends them. Every write that changes data also writes an audit row in the same transaction.
"""

from __future__ import annotations

import logging
import uuid
from collections.abc import Sequence
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import and_, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncConnection, AsyncEngine

from contracts.db import tables as t
from contracts.rules import Firing
from contracts.vision import ZoneCount
from vision.strip import StripPicture

log = logging.getLogger(__name__)

ACTOR = "system:vision"
STATUS_OPEN = "open"
STATUS_RESOLVED = "resolved"
REASON_AUTO = "auto"
KIND_SNAPSHOT = "snapshot"
KIND_STRIP = "strip"


def idempotency_key(f: Firing) -> str:
    """`rule_key:version:subject:condition_since`, so a restart never doubles an incident."""
    return f"{f.rule_id}:{f.rule_version}:{f.subject_id}:{f.condition_since.isoformat()}"


def explanation_payload(
    f: Firing,
    *,
    model_name: str,
    smoothing_seconds: float,
    checks_per_second: float,
    zone_count: ZoneCount | None,
    camera_health: dict[str, str],
    covered_percent: int = 0,
) -> dict[str, Any]:
    """Why the rule fired (blueprint 1.2 rule 2, R4): every Firing field plus what was seen."""
    return {
        **f.model_dump(mode="json"),
        "model_name": model_name,
        "smoothing_seconds": smoothing_seconds,
        "checks_per_second": checks_per_second,
        "zone_count": None
        if zone_count is None
        else {
            "count": zone_count.count,
            "state": zone_count.state.value,
            "partly_seen": zone_count.partly_seen,
        },
        "camera_health": camera_health,
        "covered_percent": covered_percent,
        "told": [],
    }


def incident_row(
    f: Firing, site_id: uuid.UUID, model_name: str, explanation: dict[str, Any]
) -> dict[str, Any]:
    return {
        "id": uuid.uuid4(),
        "site_id": site_id,
        "rule_key": uuid.UUID(f.rule_id),
        "rule_version": f.rule_version,
        "subject_id": uuid.UUID(f.subject_id),
        "severity": f.severity.value,
        "status": STATUS_OPEN,
        "opened_at": f.fired_at,
        "condition_since": f.condition_since,
        "measure": f.measure,
        "compare": f.compare.value,
        "threshold": f.threshold,
        "value": f.value,
        "model_name": model_name,
        "explanation": explanation,
        "idempotency_key": idempotency_key(f),
    }


def strip_rows(incident_id: Any, strip: Sequence[StripPicture]) -> list[dict[str, Any]]:
    return [
        {
            "incident_id": incident_id,
            "kind": KIND_STRIP,
            "path": p.path,
            "position": p.position,
            "taken_at": p.taken_at,
        }
        for p in strip
    ]


def audit_row(
    site_id: uuid.UUID, action: str, entity_id: uuid.UUID, new_value: dict[str, Any]
) -> dict[str, Any]:
    return {
        "id": uuid.uuid4(),
        "site_id": site_id,
        "actor_label": ACTOR,
        "action": action,
        "entity_type": "incident",
        "entity_id": str(entity_id),
        "new_value": new_value,
    }


class Store:
    def __init__(self, engine: AsyncEngine, site_id: uuid.UUID) -> None:
        self._engine = engine
        self._site = site_id
        self._zone_state: dict[uuid.UUID, str | None] = {}
        self._health: dict[uuid.UUID, tuple[bool, str | None] | None] = {}
        self._feet_next: dict[uuid.UUID, int] = {}

    async def zone_sample(self, zone_key: uuid.UUID, ts: datetime, count: int | None, state: str) -> None:
        stmt = insert(t.zone_samples).values(
            site_id=self._site, zone_key=zone_key, ts=ts, count=count, state=state
        )
        async with self._engine.begin() as conn:
            await conn.execute(stmt.on_conflict_do_nothing())

    async def _open_period(self, conn: AsyncConnection, table: Any, key_col: str, key: uuid.UUID) -> Any:
        query = select(table).where(
            table.c.site_id == self._site, table.c[key_col] == key, table.c.ended_at.is_(None)
        )
        return (await conn.execute(query)).first()

    async def zone_state(self, zone_key: uuid.UUID, ts: datetime, state: str) -> bool:
        """Close the open period and open a new one when the state changed. True when it changed."""
        table = t.zone_state_periods
        async with self._engine.begin() as conn:
            if zone_key not in self._zone_state:
                row = await self._open_period(conn, table, "zone_key", zone_key)
                self._zone_state[zone_key] = None if row is None else row.state
            if self._zone_state[zone_key] == state:
                return False
            await conn.execute(
                update(table)
                .where(
                    and_(
                        table.c.site_id == self._site,
                        table.c.zone_key == zone_key,
                        table.c.ended_at.is_(None),
                    )
                )
                .values(ended_at=ts)
            )
            values = {"site_id": self._site, "zone_key": zone_key, "state": state, "started_at": ts}
            await conn.execute(insert(table).values(**values).on_conflict_do_nothing())
        self._zone_state[zone_key] = state
        return True

    async def camera_health(
        self, camera_id: uuid.UUID, ts: datetime, healthy: bool, reason: str | None
    ) -> bool:
        table = t.camera_health_periods
        new = (healthy, reason)
        async with self._engine.begin() as conn:
            if camera_id not in self._health:
                row = await self._open_period(conn, table, "camera_id", camera_id)
                self._health[camera_id] = None if row is None else (row.healthy, row.reason)
            if self._health[camera_id] == new:
                return False
            await conn.execute(
                update(table)
                .where(
                    and_(
                        table.c.site_id == self._site,
                        table.c.camera_id == camera_id,
                        table.c.ended_at.is_(None),
                    )
                )
                .values(ended_at=ts)
            )
            values = {
                "site_id": self._site,
                "camera_id": camera_id,
                "healthy": healthy,
                "reason": reason,
                "started_at": ts,
            }
            await conn.execute(insert(table).values(**values).on_conflict_do_nothing())
        self._health[camera_id] = new
        return True

    async def create_incident(
        self, row: dict[str, Any], snapshot_path: str | None = None, strip: Sequence[StripPicture] = ()
    ) -> uuid.UUID | None:
        """Insert with ON CONFLICT DO NOTHING. None when the key or the one-open rule already holds one.

        The snapshot and strip rows and the audit row go in the same transaction; the audit row names them.
        """
        async with self._engine.begin() as conn:
            stmt = insert(t.incidents).values(**row).on_conflict_do_nothing().returning(t.incidents.c.id)
            new_id = (await conn.execute(stmt)).scalar()
            if new_id is None:
                log.info("incident not created, one exists: %s", row["idempotency_key"])
                return None
            new_value: dict[str, Any] = {"status": STATUS_OPEN, "key": row["idempotency_key"]}
            if snapshot_path is not None:
                new_value["snapshot"] = snapshot_path
                media = {"incident_id": new_id, "kind": KIND_SNAPSHOT, "path": snapshot_path}
                await conn.execute(insert(t.incident_media).values(**media))
            if strip:
                new_value["strip"] = [p.path for p in strip]
                await conn.execute(insert(t.incident_media).values(strip_rows(new_id, strip)))
            await conn.execute(
                insert(t.audit_log).values(**audit_row(self._site, "incident.create", new_id, new_value))
            )
        return uuid.UUID(str(new_id))

    async def condition_end(
        self, rule_key: str, subject_id: str, ended_at: datetime, reason: str
    ) -> uuid.UUID | None:
        """Record when the open incident's condition stopped (A-10), audited in one transaction.

        Written once: a later end never replaces the first, so a gap is never counted as going on.
        """
        inc = t.incidents
        stmt = (
            update(inc)
            .where(
                inc.c.site_id == self._site,
                inc.c.rule_key == uuid.UUID(rule_key),
                inc.c.subject_id == uuid.UUID(subject_id),
                inc.c.status != STATUS_RESOLVED,
                inc.c.condition_ended_at.is_(None),
            )
            .values(condition_ended_at=ended_at, condition_end_reason=reason)
            .returning(inc.c.id)
        )
        async with self._engine.begin() as conn:
            found = (await conn.execute(stmt)).scalar()
            if found is None:
                return None
            value = {"condition_ended_at": ended_at.isoformat(), "reason": reason}
            audit = audit_row(self._site, "incident.condition_end", found, value)
            await conn.execute(insert(t.audit_log).values(**audit))
        return uuid.UUID(str(found))

    async def open_incidents(self) -> set[tuple[str, str]]:
        """(rule_key, subject_id) of incidents not resolved yet, so a restart can resolve them later."""
        query = select(t.incidents.c.rule_key, t.incidents.c.subject_id).where(
            t.incidents.c.site_id == self._site, t.incidents.c.status != STATUS_RESOLVED
        )
        async with self._engine.connect() as conn:
            return {(str(r.rule_key), str(r.subject_id)) for r in (await conn.execute(query)).all()}

    async def resolve_open(self, rule_key: str, subject_id: str, ts: datetime) -> uuid.UUID | None:
        """Auto-resolve the open incident of this rule and subject, with its audit row, in one transaction."""
        inc = t.incidents
        stmt = (
            update(inc)
            .where(
                inc.c.site_id == self._site,
                inc.c.rule_key == uuid.UUID(rule_key),
                inc.c.subject_id == uuid.UUID(subject_id),
                inc.c.status != STATUS_RESOLVED,
            )
            .values(status=STATUS_RESOLVED, resolved_by=ACTOR, resolved_at=ts, resolved_reason=REASON_AUTO)
            .returning(inc.c.id)
        )
        async with self._engine.begin() as conn:
            found = (await conn.execute(stmt)).scalar()
            if found is None:
                return None
            audit = audit_row(
                self._site, "incident.auto_resolve", found, {"status": STATUS_RESOLVED, "reason": REASON_AUTO}
            )
            await conn.execute(insert(t.audit_log).values(**audit))
        return uuid.UUID(str(found))

    async def add_repeat(self, rule_key: str, subject_id: str, ts: datetime) -> uuid.UUID | None:
        """Count a repeat on the newest incident of this rule and subject (D45), audited in one transaction.

        None when the rule has no incident yet for this subject.
        """
        inc = t.incidents
        newest = (
            select(inc.c.id)
            .where(
                inc.c.site_id == self._site,
                inc.c.rule_key == uuid.UUID(rule_key),
                inc.c.subject_id == uuid.UUID(subject_id),
            )
            .order_by(inc.c.opened_at.desc())
            .limit(1)
            .scalar_subquery()
        )
        stmt = (
            update(inc)
            .where(inc.c.id == newest)
            .values(repeats=inc.c.repeats + 1, last_repeat_at=ts)
            .returning(inc.c.id, inc.c.repeats)
        )
        async with self._engine.begin() as conn:
            row = (await conn.execute(stmt)).first()
            if row is None:
                return None
            audit = audit_row(
                self._site, "incident.repeat", row.id, {"repeats": row.repeats, "at": ts.isoformat()}
            )
            await conn.execute(insert(t.audit_log).values(**audit))
        return uuid.UUID(str(row.id))

    async def foot_points(
        self, camera_id: uuid.UUID, ts: datetime, points: Sequence[tuple[float, float]], keep: int
    ) -> None:
        """Save foot positions into the camera's ring of `keep` slots, oldest overwritten. Positions only."""
        if not points or keep < 1:
            return
        table = t.foot_points
        start = self._feet_next.get(camera_id)
        async with self._engine.begin() as conn:
            if start is None:
                last = await conn.execute(
                    select(table.c.slot)
                    .where(table.c.site_id == self._site, table.c.camera_id == camera_id)
                    .order_by(table.c.ts.desc(), table.c.slot.desc())
                    .limit(1)
                )
                row = last.first()
                start = 0 if row is None else row.slot + 1
            rows = [
                {
                    "site_id": self._site,
                    "camera_id": camera_id,
                    "slot": (start + i) % keep,
                    "x": x,
                    "y": y,
                    "ts": ts,
                }
                for i, (x, y) in enumerate(points[:keep])
            ]
            stmt = insert(table).values(rows)
            stmt = stmt.on_conflict_do_update(
                index_elements=[table.c.site_id, table.c.camera_id, table.c.slot],
                set_={"x": stmt.excluded.x, "y": stmt.excluded.y, "ts": stmt.excluded.ts},
            )
            await conn.execute(stmt)
        self._feet_next[camera_id] = (start + len(rows)) % keep

    async def loaded_version(self, number: int) -> None:
        """Tell the backend which published version is now running."""
        table = t.vision_status
        now = datetime.now(UTC)
        stmt = insert(table).values(site_id=self._site, loaded_version=number, updated_at=now)
        stmt = stmt.on_conflict_do_update(
            index_elements=[table.c.site_id],
            set_={"loaded_version": stmt.excluded.loaded_version, "updated_at": stmt.excluded.updated_at},
        )
        async with self._engine.begin() as conn:
            await conn.execute(stmt)

    async def watermark(self, camera_id: uuid.UUID, ts: datetime) -> None:
        """Last frame time handled for the camera (R55). Never moves backwards."""
        table = t.vision_watermarks
        stmt = insert(table).values(site_id=self._site, camera_id=camera_id, last_ts=ts)
        stmt = stmt.on_conflict_do_update(
            index_elements=[table.c.site_id, table.c.camera_id],
            set_={"last_ts": stmt.excluded.last_ts},
            where=table.c.last_ts < stmt.excluded.last_ts,
        )
        async with self._engine.begin() as conn:
            await conn.execute(stmt)
