"""Incident database access."""

from __future__ import annotations

import uuid
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime

from sqlalchemy import ColumnElement, false, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.core.paging import PageParams
from backend.app.modules.incidents.models import Incident, IncidentMedia


@dataclass(frozen=True)
class IncidentFilter:
    status: str | None = None
    severity: str | None = None
    subject_id: uuid.UUID | None = None
    date_from: datetime | None = None
    date_to: datetime | None = None
    # Zones and cameras this person may see (D69). None means all.
    subjects: frozenset[uuid.UUID] | None = None
    # Search (zone or rule name): the zones and rules whose name matched. None means no search.
    matched: tuple[frozenset[uuid.UUID], frozenset[uuid.UUID]] | None = None

    def clauses(self, site_id: uuid.UUID) -> list[ColumnElement[bool]]:
        found: list[ColumnElement[bool]] = [Incident.site_id == site_id]
        if self.status:
            found.append(Incident.status == self.status)
        if self.severity:
            found.append(Incident.severity == self.severity)
        if self.subject_id:
            found.append(Incident.subject_id == self.subject_id)
        if self.subjects is not None:
            found.append(Incident.subject_id.in_(self.subjects))
        if self.date_from:
            found.append(Incident.opened_at >= self.date_from)
        if self.date_to:
            found.append(Incident.opened_at < self.date_to)
        if self.matched is not None:
            zones, rules = self.matched
            if zones or rules:
                found.append(or_(Incident.subject_id.in_(zones), Incident.rule_key.in_(rules)))
            else:
                found.append(false())
        return found


async def list_incidents(
    session: AsyncSession, site_id: uuid.UUID, params: PageParams, filters: IncidentFilter
) -> tuple[Sequence[Incident], int]:
    where = filters.clauses(site_id)
    query = (
        select(Incident)
        .where(*where)
        .order_by(Incident.opened_at.desc(), Incident.id)
        .offset(params.offset)
        .limit(params.limit)
    )
    rows = (await session.scalars(query)).all()
    total = await session.scalar(select(func.count()).select_from(Incident).where(*where))
    return rows, total or 0


async def get(
    session: AsyncSession, site_id: uuid.UUID, incident_id: uuid.UUID, *, lock: bool = False
) -> Incident | None:
    """Lock the row when changing it, so two identical requests are handled one after the other."""
    query = select(Incident).where(Incident.id == incident_id, Incident.site_id == site_id)
    if lock:
        query = query.with_for_update()
    return await session.scalar(query)


KIND_STRIP = "strip"


async def strip_media(session: AsyncSession, incident_id: uuid.UUID) -> Sequence[IncidentMedia]:
    """The incident's strip pictures in order (A-11). Empty for alerts without one."""
    query = (
        select(IncidentMedia)
        .where(
            IncidentMedia.incident_id == incident_id,
            IncidentMedia.kind == KIND_STRIP,
            IncidentMedia.position.is_not(None),
            IncidentMedia.taken_at.is_not(None),
        )
        .order_by(IncidentMedia.position)
    )
    return (await session.scalars(query)).all()


async def snapshot_path(session: AsyncSession, incident_id: uuid.UUID) -> str | None:
    """The stored path (relative to the media folder) of the incident's blurred snapshot, if any."""
    query = (
        select(IncidentMedia.path)
        .where(IncidentMedia.incident_id == incident_id, IncidentMedia.kind == "snapshot")
        .order_by(IncidentMedia.created_at)
        .limit(1)
    )
    return await session.scalar(query)


async def open_rule_keys(session: AsyncSession, site_id: uuid.UUID) -> set[uuid.UUID]:
    stmt = select(Incident.rule_key).where(Incident.site_id == site_id, Incident.status != "resolved")
    return set((await session.scalars(stmt.distinct())).all())
