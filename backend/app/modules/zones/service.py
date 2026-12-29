"""Zones inside a draft version. Shapes are fractions of the picture (D18)."""

from __future__ import annotations

import uuid
from collections.abc import Sequence

from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.core.errors import AppError, ConflictError, NotFoundError
from backend.app.modules.cameras import service as cameras
from backend.app.modules.logs import service as audit
from backend.app.modules.rules import service as versions
from backend.app.modules.rules.models import ConfigVersion
from backend.app.modules.zones import kinds, repository
from backend.app.modules.zones.models import FootPoint, Zone
from backend.app.modules.zones.schemas import ZoneIn, ZonePatch
from contracts.vision import IGNORE_KIND, Point, ZoneDef, ZoneKind, read_kind, shape_problem

ZONE_ENTITY = "zone"
REFUSED = 422


async def exists(session: AsyncSession, site_id: uuid.UUID, zone_key: uuid.UUID) -> bool:
    return await repository.key_exists(session, site_id, zone_key)


async def list_for_version(session: AsyncSession, version_id: uuid.UUID) -> Sequence[Zone]:
    return await repository.list_for_version(session, version_id)


async def kinds_of(
    session: AsyncSession, site_id: uuid.UUID, rows: Sequence[Zone]
) -> dict[uuid.UUID, ZoneKind]:
    """Whether each zone is watched or ignored (D51), by zone key."""
    return {row.zone_key: await kinds.kind_of(session, site_id, row) for row in rows}


async def visible_for_version(session: AsyncSession, site_id: uuid.UUID, version_id: uuid.UUID) -> list[Zone]:
    """The zones of a version without the Ignore areas, for zone lists, pickers and reports."""
    rows = await repository.list_for_version(session, version_id)
    found = await kinds_of(session, site_id, rows)
    return [row for row in rows if found[row.zone_key] != IGNORE_KIND]


async def keys_within(
    session: AsyncSession, site_id: uuid.UUID, allowed: frozenset[uuid.UUID]
) -> frozenset[uuid.UUID]:
    """Zones, in any version, that only these cameras have ever watched."""
    seen: dict[uuid.UUID, set[uuid.UUID]] = {}
    for zone_key, camera_id in await repository.links(session, site_id):
        seen.setdefault(zone_key, set()).add(camera_id)
    return frozenset(key for key, watching in seen.items() if watching <= allowed)


async def camera_ids(session: AsyncSession, zone_id: uuid.UUID) -> Sequence[uuid.UUID]:
    return await repository.camera_ids(session, zone_id)


async def owner_camera_id(session: AsyncSession, zone_id: uuid.UUID) -> uuid.UUID | None:
    """The camera whose runner writes this zone's state: the lowest enabled camera id, as vision picks it."""
    enabled = await cameras.enabled_ids(session, list(await repository.camera_ids(session, zone_id)))
    return min(enabled) if enabled else None


def _uuid(text: str, what: str) -> uuid.UUID:
    try:
        return uuid.UUID(text)
    except ValueError as exc:
        raise AppError(f"A {what} id must be a UUID.") from exc


async def add_zone(
    session: AsyncSession,
    version_id: uuid.UUID,
    zone: ZoneDef,
    *,
    actor_label: str,
    actor_user_id: uuid.UUID | None = None,
) -> Zone:
    version = await versions.require_draft(session, version_id)
    zone_key = _uuid(zone.zone_id, "zone")
    camera_ids = [_uuid(c, "camera") for c in zone.camera_ids]
    for camera_id in camera_ids:
        if not await cameras.exists(session, version.site_id, camera_id):
            raise NotFoundError("A camera of this zone was not found.")
    polygon = [p.model_dump() for p in zone.polygon]
    row = Zone(
        site_id=version.site_id,
        config_version_id=version.id,
        zone_key=zone_key,
        name=zone.name,
        polygon=polygon,
        min_people=zone.min_people,
        max_people=zone.max_people,
    )
    try:
        await repository.add(session, row, camera_ids)
    except IntegrityError as exc:
        raise ConflictError("That zone is already in this version.") from exc
    await audit.record(
        session,
        action="zone.create",
        entity_type=ZONE_ENTITY,
        entity_id=str(zone_key),
        actor_user_id=actor_user_id,
        actor_label=actor_label,
        site_id=version.site_id,
        new_value={
            "version": version.number,
            "name": zone.name,
            "polygon": polygon,
            "min_people": zone.min_people,
            "max_people": zone.max_people,
            "camera_ids": [str(c) for c in camera_ids],
        },
    )
    return row


def _check(polygon: Sequence[Point]) -> None:
    problem = shape_problem(list(polygon))
    if problem is not None:
        raise AppError(problem, REFUSED)


async def view(
    session: AsyncSession, site_id: uuid.UUID, camera_id: uuid.UUID
) -> tuple[ConfigVersion | None, Sequence[Zone]]:
    """The draft if there is one, else the latest published version, with this camera's zones."""
    if not await cameras.exists(session, site_id, camera_id):
        raise NotFoundError("That camera was not found.")
    version = await versions.get_draft(session, site_id) or await versions.latest_published(session, site_id)
    if version is None:
        return None, []
    return version, await repository.for_camera(session, version.id, camera_id)


async def on_camera(session: AsyncSession, site_id: uuid.UUID, camera_id: uuid.UUID) -> bool:
    """True when the draft or the published version has a zone on this camera."""
    for version in (
        await versions.get_draft(session, site_id),
        await versions.latest_published(session, site_id),
    ):
        if version is not None and await repository.for_camera(session, version.id, camera_id):
            return True
    return False


async def feet(session: AsyncSession, site_id: uuid.UUID, camera_id: uuid.UUID) -> Sequence[FootPoint]:
    if not await cameras.exists(session, site_id, camera_id):
        raise NotFoundError("That camera was not found.")
    return await repository.feet(session, site_id, camera_id)


async def copy_zones(session: AsyncSession, source: ConfigVersion, target: ConfigVersion) -> int:
    """Copy the zones of one version, with their cameras, into another. Zone keys stay the same."""
    copied = 0
    for old in await repository.list_for_version(session, source.id):
        row = Zone(
            site_id=target.site_id,
            config_version_id=target.id,
            zone_key=old.zone_key,
            name=old.name,
            polygon=old.polygon,
            min_people=old.min_people,
            max_people=old.max_people,
            purpose=old.purpose,
        )
        await repository.add(session, row, await repository.camera_ids(session, old.id))
        copied += 1
    return copied


async def delete_for_version(session: AsyncSession, version_id: uuid.UUID) -> None:
    """Remove every zone of a draft (used when the draft is discarded)."""
    await versions.require_draft(session, version_id)
    for row in await repository.list_for_version(session, version_id):
        await repository.delete(session, row)


async def snapshots(session: AsyncSession, version_id: uuid.UUID) -> dict[uuid.UUID, dict[str, object]]:
    """Each zone of a version as plain values, for See changes."""
    out: dict[uuid.UUID, dict[str, object]] = {}
    for row in await repository.list_for_version(session, version_id):
        cams = sorted(str(c) for c in await repository.camera_ids(session, row.id))
        out[row.zone_key] = {**_snapshot(row), "camera_ids": cams}
    return out


async def ensure_draft(
    session: AsyncSession, site_id: uuid.UUID, *, actor_label: str, actor_user_id: uuid.UUID | None
) -> ConfigVersion:
    """The open draft, or a new one that starts with the published zones with its rules."""
    draft = await versions.get_draft(session, site_id)
    if draft is not None:
        return draft
    draft = await versions.create_draft(
        session, site_id, actor_label=actor_label, actor_user_id=actor_user_id
    )
    published = await versions.latest_published(session, site_id)
    copied = await copy_zones(session, published, draft) if published else 0
    rule_count = await versions.copy_rules(session, published, draft) if published else 0
    await audit.record(
        session,
        action="version.copy_zones",
        entity_type="config_version",
        entity_id=str(draft.id),
        actor_user_id=actor_user_id,
        actor_label=actor_label,
        site_id=site_id,
        new_value={"number": draft.number, "zones": copied, "rules": rule_count},
    )
    return draft


async def create_in_draft(
    session: AsyncSession, site_id: uuid.UUID, body: ZoneIn, *, actor_label: str, actor_user_id: uuid.UUID
) -> Zone:
    """A new area with no limits of its own (D51); its rules give it meaning."""
    _check(body.polygon)
    draft = await ensure_draft(session, site_id, actor_label=actor_label, actor_user_id=actor_user_id)
    zone = ZoneDef(
        zone_id=str(uuid.uuid4()),
        name=body.name.strip() or body.name,
        polygon=tuple(body.polygon),
        camera_ids=(str(body.camera_id),),
        min_people=0,
        max_people=None,
    )
    row = await add_zone(session, draft.id, zone, actor_label=actor_label, actor_user_id=actor_user_id)
    kind = kinds.kind_for(body.ignored)
    await kinds.store(session, site_id, row, kind, actor_label, actor_user_id)
    row.purpose = kind
    await session.flush()
    return row


async def restore_kinds(
    session: AsyncSession,
    site_id: uuid.UUID,
    version_id: uuid.UUID,
    *,
    actor_label: str,
    actor_user_id: uuid.UUID,
) -> None:
    """Undo of a version also puts back which of its areas were ignored (D47, D51)."""
    rows = await repository.list_for_version(session, version_id)
    await kinds.put_back(session, site_id, rows, actor_label, actor_user_id)


async def _in_draft(
    session: AsyncSession,
    site_id: uuid.UUID,
    zone_key: uuid.UUID,
    *,
    actor_label: str,
    actor_user_id: uuid.UUID,
) -> tuple[ConfigVersion, Zone]:
    draft = await ensure_draft(session, site_id, actor_label=actor_label, actor_user_id=actor_user_id)
    row = await repository.get_by_key(session, draft.id, zone_key)
    if row is None:
        raise NotFoundError("That zone was not found.")
    return draft, row


def _snapshot(row: Zone) -> dict[str, object]:
    return {
        "name": row.name,
        "polygon": row.polygon,
        "ignored": read_kind(row.purpose) == IGNORE_KIND,
    }


async def update_in_draft(
    session: AsyncSession,
    site_id: uuid.UUID,
    zone_key: uuid.UUID,
    body: ZonePatch,
    *,
    actor_label: str,
    actor_user_id: uuid.UUID,
) -> Zone:
    draft, row = await _in_draft(
        session, site_id, zone_key, actor_label=actor_label, actor_user_id=actor_user_id
    )
    old = _snapshot(row)
    polygon = [p.model_dump() for p in body.polygon] if body.polygon is not None else row.polygon
    _check([Point(**p) for p in polygon])
    if body.ignored is not None:
        kind = kinds.kind_for(body.ignored)
        await kinds.store(session, site_id, row, kind, actor_label, actor_user_id)
        row.purpose = kind
    row.name = body.name.strip() if body.name else row.name
    row.polygon = polygon
    await session.flush()
    await audit.record(
        session,
        action="zone.update",
        entity_type=ZONE_ENTITY,
        entity_id=str(zone_key),
        actor_user_id=actor_user_id,
        actor_label=actor_label,
        site_id=site_id,
        old_value=old,
        new_value={"version": draft.number, **_snapshot(row)},
    )
    return row


async def delete_in_draft(
    session: AsyncSession,
    site_id: uuid.UUID,
    zone_key: uuid.UUID,
    *,
    actor_label: str,
    actor_user_id: uuid.UUID,
) -> None:
    draft, row = await _in_draft(
        session, site_id, zone_key, actor_label=actor_label, actor_user_id=actor_user_id
    )
    old = _snapshot(row)
    await repository.delete(session, row)
    await audit.record(
        session,
        action="zone.delete",
        entity_type=ZONE_ENTITY,
        entity_id=str(zone_key),
        actor_user_id=actor_user_id,
        actor_label=actor_label,
        site_id=site_id,
        old_value=old,
        new_value={"version": draft.number},
    )


async def name_of(session: AsyncSession, zone_key: uuid.UUID) -> str | None:
    return await repository.name_of_key(session, zone_key)
