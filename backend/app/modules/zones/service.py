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
from backend.app.modules.zones import purposes, repository
from backend.app.modules.zones.models import FootPoint, Zone
from backend.app.modules.zones.schemas import ZoneIn, ZonePatch
from contracts.vision import Point, ZoneDef, ZonePurpose, purpose_limits, shape_problem

ZONE_ENTITY = "zone"
REFUSED = 422
IGNORE: ZonePurpose = "ignore"


async def exists(session: AsyncSession, site_id: uuid.UUID, zone_key: uuid.UUID) -> bool:
    return await repository.key_exists(session, site_id, zone_key)


async def list_for_version(session: AsyncSession, version_id: uuid.UUID) -> Sequence[Zone]:
    return await repository.list_for_version(session, version_id)


async def purposes_of(
    session: AsyncSession, site_id: uuid.UUID, rows: Sequence[Zone]
) -> dict[uuid.UUID, ZonePurpose]:
    """What each zone is for (D47), by zone key."""
    return {row.zone_key: await purposes.purpose_of(session, site_id, row) for row in rows}


async def visible_for_version(session: AsyncSession, site_id: uuid.UUID, version_id: uuid.UUID) -> list[Zone]:
    """The zones of a version without the Ignore areas, for zone lists, pickers and reports."""
    rows = await repository.list_for_version(session, version_id)
    found = await purposes_of(session, site_id, rows)
    return [row for row in rows if found[row.zone_key] != IGNORE]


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


def _check(polygon: Sequence[Point], min_people: int, max_people: int | None) -> None:
    problem = shape_problem(list(polygon))
    if problem is None and max_people is not None and max_people < min_people:
        problem = "People allowed cannot be fewer than people needed."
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
    low, high = (
        (body.min_people, body.max_people)
        if body.purpose is None
        else purpose_limits(body.purpose, body.people)
    )
    _check(body.polygon, low, high)
    draft = await ensure_draft(session, site_id, actor_label=actor_label, actor_user_id=actor_user_id)
    zone = ZoneDef(
        zone_id=str(uuid.uuid4()),
        name=body.name.strip() or body.name,
        polygon=tuple(body.polygon),
        camera_ids=(str(body.camera_id),),
        min_people=low,
        max_people=high,
    )
    row = await add_zone(session, draft.id, zone, actor_label=actor_label, actor_user_id=actor_user_id)
    if body.purpose is not None:
        await purposes.store(session, site_id, row, body.purpose, actor_label, actor_user_id)
        row.purpose = body.purpose
        await session.flush()
    return row


async def restore_purposes(
    session: AsyncSession,
    site_id: uuid.UUID,
    version_id: uuid.UUID,
    *,
    actor_label: str,
    actor_user_id: uuid.UUID,
) -> None:
    """Undo of a version also puts back what its zones were for (D47)."""
    rows = await repository.list_for_version(session, version_id)
    await purposes.put_back(session, site_id, rows, actor_label, actor_user_id)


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
        "min_people": row.min_people,
        "max_people": row.max_people,
    }


async def _patched_limits(
    session: AsyncSession, site_id: uuid.UUID, row: Zone, body: ZonePatch
) -> tuple[int, int | None]:
    """Limits from a purpose or a number when one is sent (D47), else the min and max as sent."""
    if body.purpose is None and body.people is None:
        low = body.min_people if body.min_people is not None else row.min_people
        return low, body.max_people if "max_people" in body.model_fields_set else row.max_people
    purpose = body.purpose or await purposes.purpose_of(session, site_id, row)
    return purpose_limits(purpose, body.people or purposes.people_of(purpose, row))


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
    min_people, max_people = await _patched_limits(session, site_id, row, body)
    _check([Point(**p) for p in polygon], min_people, max_people)
    if body.purpose is not None:
        await purposes.store(session, site_id, row, body.purpose, actor_label, actor_user_id)
        row.purpose = body.purpose
    row.name = body.name.strip() if body.name else row.name
    row.polygon, row.min_people, row.max_people = polygon, min_people, max_people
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
