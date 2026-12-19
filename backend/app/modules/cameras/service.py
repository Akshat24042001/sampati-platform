"""Cameras. Only file cameras (a clip on disk) until the camera wizard and stored logins (P3-01, P3-02)."""

from __future__ import annotations

import uuid

from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.core.errors import AppError, ConflictError
from backend.app.modules.cameras import repository
from backend.app.modules.cameras.models import Camera
from backend.app.modules.logs import service as audit

CAMERA_ENTITY = "camera"
FILE_KIND = "file"


async def exists(session: AsyncSession, site_id: uuid.UUID, camera_id: uuid.UUID) -> bool:
    return await repository.get(session, site_id, camera_id) is not None


async def enabled_ids(session: AsyncSession, ids: list[uuid.UUID]) -> set[uuid.UUID]:
    """The cameras among `ids` that are switched on (vision watches only these)."""
    return await repository.enabled_ids(session, ids) if ids else set()


async def get_by_name(session: AsyncSession, site_id: uuid.UUID, name: str) -> Camera | None:
    return await repository.get_by_name(session, site_id, name)


async def create_file_camera(
    session: AsyncSession,
    site_id: uuid.UUID,
    name: str,
    file_path: str,
    *,
    actor_label: str,
    actor_user_id: uuid.UUID | None = None,
) -> Camera:
    name = name.strip()
    if not name or not file_path.strip():
        raise AppError("A camera needs a name and a clip path.")
    camera = Camera(site_id=site_id, name=name, source_kind=FILE_KIND, file_path=file_path.strip())
    try:
        await repository.add(session, camera)
    except IntegrityError as exc:
        raise ConflictError("A camera with that name already exists.") from exc
    await audit.record(
        session,
        action="camera.create",
        entity_type=CAMERA_ENTITY,
        entity_id=str(camera.id),
        actor_user_id=actor_user_id,
        actor_label=actor_label,
        site_id=site_id,
        new_value={"name": camera.name, "source_kind": FILE_KIND, "file_path": camera.file_path},
    )
    return camera
