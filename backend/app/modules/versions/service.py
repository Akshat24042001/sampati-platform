"""Publish, undo, discard and See changes for the draft (blueprint 4.4).

Vision picks up a newly published version on its own (vision/service.py poll_versions).
"""

from __future__ import annotations

import uuid
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.core.errors import ConflictError, NotFoundError
from backend.app.modules.health import service as vision_health
from backend.app.modules.logs import service as audit
from backend.app.modules.rules import service as rules
from backend.app.modules.rules.models import PUBLISHED, ConfigVersion
from backend.app.modules.settings import service as settings_service
from backend.app.modules.versions.diff import diff_items
from backend.app.modules.versions.schemas import ChangesOut, ItemChange, VersionOut, VisionVersionOut
from backend.app.modules.zones import service as zones

ENTITY = "config_version"


async def list_versions(session: AsyncSession, site_id: uuid.UUID) -> list[VersionOut]:
    rows = await rules.list_versions(session, site_id)
    live = next((v.number for v in rows if v.status == PUBLISHED), None)
    return [VersionOut.of(v, v.number == live) for v in rows]


async def _rule_snapshots(session: AsyncSession, version_id: uuid.UUID) -> dict[str, dict[str, Any]]:
    out: dict[str, dict[str, Any]] = {}
    for row in await rules.list_rules(session, version_id):
        values = rules.rule_out(row).model_dump(mode="json")
        key = values.pop("rule_key")
        out[key] = values
    return out


async def _zone_snapshots(session: AsyncSession, version_id: uuid.UUID) -> dict[str, dict[str, Any]]:
    return {str(k): dict(v) for k, v in (await zones.snapshots(session, version_id)).items()}


async def _changes(
    session: AsyncSession, base: ConfigVersion | None, draft: ConfigVersion
) -> list[ItemChange]:
    old_zones = await _zone_snapshots(session, base.id) if base else {}
    old_rules = await _rule_snapshots(session, base.id) if base else {}
    return [
        *diff_items("zone", old_zones, await _zone_snapshots(session, draft.id)),
        *diff_items("rule", old_rules, await _rule_snapshots(session, draft.id)),
    ]


async def changes(session: AsyncSession, site_id: uuid.UUID) -> ChangesOut:
    base = await rules.latest_published(session, site_id)
    draft = await rules.get_draft(session, site_id)
    if draft is None:
        return ChangesOut(base=base.number if base else None, draft=None, changes=[])
    found = await _changes(session, base, draft)
    return ChangesOut(base=base.number if base else None, draft=draft.number, changes=found)


async def vision_version(session: AsyncSession, site_id: uuid.UUID) -> VisionVersionOut:
    base = await rules.latest_published(session, site_id)
    loaded = await vision_health.loaded_version(session, site_id)
    wait = await settings_service.site_value(session, "versions.camera_wait_seconds")
    return VisionVersionOut(
        published=base.number if base else None, loaded=loaded, wait_seconds=int(str(wait))
    )


async def _require_draft(session: AsyncSession, site_id: uuid.UUID) -> ConfigVersion:
    draft = await rules.get_draft(session, site_id)
    if draft is None:
        raise NotFoundError("There is no draft. Change a zone or a rule first.")
    return draft


async def _check_links(session: AsyncSession, draft: ConfigVersion) -> None:
    """Every zone a rule points at must still be in the draft."""
    keys = {str(z.zone_key) for z in await zones.list_for_version(session, draft.id)}
    for row in await rules.list_rules(session, draft.id):
        if any(z not in keys for z in rules.parse_rule(row).zone_ids):
            raise ConflictError(
                f"The rule {row.name} points at a zone that was removed. Change or delete it."
            )


async def publish(
    session: AsyncSession, site_id: uuid.UUID, note: str | None, *, actor_label: str, actor_user_id: uuid.UUID
) -> VersionOut:
    draft = await _require_draft(session, site_id)
    await _check_links(session, draft)
    version = await rules.publish(
        session, draft.id, actor_label=actor_label, actor_user_id=actor_user_id, note=_clean(note)
    )
    return VersionOut.of(version, True)


async def discard(
    session: AsyncSession, site_id: uuid.UUID, *, actor_label: str, actor_user_id: uuid.UUID
) -> None:
    draft = await _require_draft(session, site_id)
    number, draft_id = draft.number, draft.id
    await zones.delete_for_version(session, draft.id)
    await rules.drop_draft_rules_and_version(session, draft)
    await audit.record(
        session,
        action="version.discard",
        entity_type=ENTITY,
        entity_id=str(draft_id),
        actor_user_id=actor_user_id,
        actor_label=actor_label,
        site_id=site_id,
        old_value={"number": number},
    )


async def restore(
    session: AsyncSession,
    site_id: uuid.UUID,
    number: int,
    note: str | None,
    *,
    actor_label: str,
    actor_user_id: uuid.UUID,
) -> VersionOut:
    """Undo: publish a copy of an older version as a new number. History is never rewritten."""
    if await rules.get_draft(session, site_id) is not None:
        raise ConflictError("There is a draft. Publish it or discard it first.")
    source = await rules.get_version_by_number(session, site_id, number)
    if source is None or source.status != PUBLISHED:
        raise NotFoundError("That version was not found.")
    live = await rules.latest_published(session, site_id)
    if live is not None and live.number == number:
        raise ConflictError(f"Version {number} is already in use.")
    target = await rules.create_draft(session, site_id, actor_label=actor_label, actor_user_id=actor_user_id)
    zone_count = await zones.copy_zones(session, source, target)
    await zones.restore_purposes(
        session, site_id, target.id, actor_label=actor_label, actor_user_id=actor_user_id
    )
    rule_count = await rules.copy_rules(session, source, target)
    await audit.record(
        session,
        action="version.restore",
        entity_type=ENTITY,
        entity_id=str(target.id),
        actor_user_id=actor_user_id,
        actor_label=actor_label,
        site_id=site_id,
        new_value={"number": target.number, "from": number, "zones": zone_count, "rules": rule_count},
    )
    version = await rules.publish(
        session, target.id, actor_label=actor_label, actor_user_id=actor_user_id, note=_clean(note)
    )
    return VersionOut.of(version, True)


def _clean(note: str | None) -> str | None:
    text = (note or "").strip()
    return text or None
