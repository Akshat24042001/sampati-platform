"""Incident life (blueprint 6.3): open, acknowledged, resolved; the mark is separate.

Every change writes an audit entry in the same transaction. Vision opens incidents and resolves them
by itself (actor `system:vision`); this service is what people do through the API (R29 to R31).
"""

from __future__ import annotations

import os
import uuid
from collections.abc import Callable, Sequence
from dataclasses import replace
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.core.errors import ConflictError, NotFoundError
from backend.app.core.paging import PageParams
from backend.app.modules.access import reach
from backend.app.modules.access.principal import Principal
from backend.app.modules.incidents import repository
from backend.app.modules.incidents.models import Incident, IncidentMedia
from backend.app.modules.incidents.repository import IncidentFilter
from backend.app.modules.logs import service as audit
from backend.app.modules.rules import service as rules
from backend.app.modules.settings import service as settings_service
from backend.app.modules.zones import service as zones

ENTITY = "incident"
NOT_FOUND_MESSAGE = "That incident was not found."
ALREADY_ACKNOWLEDGED = "This incident is already acknowledged."
ALREADY_RESOLVED = "This incident is already resolved."
NO_SNAPSHOT_MESSAGE = "This incident has no picture."
DEFAULT_MEDIA_DIR = Path(__file__).resolve().parents[4] / "local" / "media"


async def _site(session: AsyncSession) -> uuid.UUID:
    return await settings_service.require_site(session)


async def list_incidents(
    session: AsyncSession, params: PageParams, filters: IncidentFilter, query: str | None = None
) -> tuple[Sequence[Incident], int]:
    """`query` searches the zone and rule names of the newest published version, any case."""
    site_id = await _site(session)
    text = (query or "").strip().lower()
    if text:
        filters = replace(filters, matched=await _matching(session, site_id, text))
    return await repository.list_incidents(session, site_id, params, filters)


async def _matching(
    session: AsyncSession, site_id: uuid.UUID, text: str
) -> tuple[frozenset[uuid.UUID], frozenset[uuid.UUID]]:
    version = await rules.latest_published(session, site_id)
    if version is None:
        return frozenset(), frozenset()
    zone_keys = {
        z.zone_key for z in await zones.list_for_version(session, version.id) if text in z.name.lower()
    }
    rule_keys = {r.rule_key for r in await rules.list_rules(session, version.id) if text in r.name.lower()}
    return frozenset(zone_keys), frozenset(rule_keys)


async def get_incident(
    session: AsyncSession, incident_id: uuid.UUID, who: Principal | None = None
) -> Incident:
    """`who` is the person asking. None is Sampati itself, which sees everything."""
    incident = await repository.get(session, await _site(session), incident_id)
    if incident is None or not await _reaches(session, who, incident):
        raise NotFoundError(NOT_FOUND_MESSAGE)
    return incident


async def _reaches(session: AsyncSession, who: Principal | None, incident: Incident) -> bool:
    seen = await reach.subjects(session, who) if who else None
    return seen is None or incident.subject_id in seen


def media_dir() -> Path:
    return Path(os.environ.get("SAMPATI_MEDIA_DIR", str(DEFAULT_MEDIA_DIR))).resolve()


def _inside_media(stored: str | None) -> Path:
    """The file under the media folder. Anything outside it, or missing, is not found."""
    if stored is None:
        raise NotFoundError(NO_SNAPSHOT_MESSAGE)
    root = media_dir()
    path = (root / stored).resolve()
    if not path.is_relative_to(root) or not path.is_file():
        raise NotFoundError(NO_SNAPSHOT_MESSAGE)
    return path


async def snapshot_file(session: AsyncSession, incident_id: uuid.UUID, who: Principal | None = None) -> Path:
    """The blurred snapshot file. Only files inside the media folder are ever served."""
    incident = await get_incident(session, incident_id, who)
    return _inside_media(await repository.snapshot_path(session, incident.id))


async def strip(
    session: AsyncSession, incident_id: uuid.UUID, who: Principal | None = None
) -> Sequence[IncidentMedia]:
    """The picture strip of the incident (A-11), in order. Empty when it has none."""
    incident = await get_incident(session, incident_id, who)
    return await repository.strip_media(session, incident.id)


async def strip_file(
    session: AsyncSession, incident_id: uuid.UUID, position: int, who: Principal | None = None
) -> Path:
    """One blurred strip picture. Only files inside the media folder are ever served."""
    found = {m.position: m.path for m in await strip(session, incident_id, who)}
    return _inside_media(found.get(position))


def _check_acknowledge(incident: Incident) -> None:
    if incident.status == "resolved":
        raise ConflictError(ALREADY_RESOLVED)
    if incident.status == "acknowledged":
        raise ConflictError(ALREADY_ACKNOWLEDGED)


def _check_resolve(incident: Incident) -> None:
    if incident.status == "resolved":
        raise ConflictError(ALREADY_RESOLVED)


async def _change(
    session: AsyncSession,
    principal: Principal,
    incident_id: uuid.UUID,
    *,
    action: str,
    idempotency_key: str | None,
    source_ip: str | None,
    check: Callable[[Incident], None],
    apply: Callable[[Incident, datetime], dict[str, Any]],
) -> Incident:
    """Lock, check, change and audit one incident. A repeated idempotency key changes nothing."""
    site_id = await _site(session)
    incident = await repository.get(session, site_id, incident_id, lock=True)
    if incident is None or not await _reaches(session, principal, incident):
        raise NotFoundError(NOT_FOUND_MESSAGE)
    if idempotency_key and await audit.has_idempotency_key(
        session,
        action=action,
        entity_type=ENTITY,
        entity_id=str(incident.id),
        idempotency_key=idempotency_key,
    ):
        return incident
    check(incident)
    old = {"status": incident.status, "mark": incident.mark}
    new = apply(incident, datetime.now(UTC))
    if idempotency_key:
        new = {**new, "idempotency_key": idempotency_key}
    await audit.record(
        session,
        action=action,
        entity_type=ENTITY,
        entity_id=str(incident.id),
        actor_label=principal.username,
        actor_user_id=principal.user_id,
        old_value=old,
        new_value=new,
        source_ip=source_ip,
        site_id=site_id,
    )
    await session.flush()
    return incident


async def acknowledge(
    session: AsyncSession,
    principal: Principal,
    incident_id: uuid.UUID,
    *,
    idempotency_key: str | None = None,
    source_ip: str | None = None,
) -> Incident:
    def apply(incident: Incident, now: datetime) -> dict[str, Any]:
        incident.status = "acknowledged"
        incident.acknowledged_by = principal.username
        incident.acknowledged_at = now
        return {"status": incident.status, "mark": incident.mark}

    return await _change(
        session, principal, incident_id, action="incident.acknowledge", idempotency_key=idempotency_key,
        source_ip=source_ip, check=_check_acknowledge, apply=apply,
    )  # fmt: skip


async def resolve(
    session: AsyncSession,
    principal: Principal,
    incident_id: uuid.UUID,
    *,
    idempotency_key: str | None = None,
    source_ip: str | None = None,
) -> Incident:
    def apply(incident: Incident, now: datetime) -> dict[str, Any]:
        incident.status = "resolved"
        incident.resolved_by = principal.username
        incident.resolved_at = now
        incident.resolved_reason = "user"
        return {"status": incident.status, "mark": incident.mark, "resolved_reason": "user"}

    return await _change(
        session, principal, incident_id, action="incident.resolve", idempotency_key=idempotency_key,
        source_ip=source_ip, check=_check_resolve, apply=apply,
    )  # fmt: skip


async def mark(
    session: AsyncSession,
    principal: Principal,
    incident_id: uuid.UUID,
    value: str,
    *,
    idempotency_key: str | None = None,
    source_ip: str | None = None,
) -> Incident:
    def apply(incident: Incident, now: datetime) -> dict[str, Any]:
        incident.mark = value
        incident.marked_by = principal.username
        incident.marked_at = now
        return {"status": incident.status, "mark": value}

    return await _change(
        session, principal, incident_id, action="incident.mark", idempotency_key=idempotency_key,
        source_ip=source_ip, check=lambda _: None, apply=apply,
    )  # fmt: skip


async def open_rule_keys(session: AsyncSession, site_id: uuid.UUID) -> set[uuid.UUID]:
    """Rules with an alert nobody has resolved yet."""
    return await repository.open_rule_keys(session, site_id)
