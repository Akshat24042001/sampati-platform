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
from backend.app.modules.zones import repository
from backend.app.modules.zones.models import Zone
from contracts.vision import ZoneDef

ZONE_ENTITY = "zone"


async def exists(session: AsyncSession, site_id: uuid.UUID, zone_key: uuid.UUID) -> bool:
    return await repository.key_exists(session, site_id, zone_key)


async def list_for_version(session: AsyncSession, version_id: uuid.UUID) -> Sequence[Zone]:
    return await repository.list_for_version(session, version_id)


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
