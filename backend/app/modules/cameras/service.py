"""Cameras: file cameras (a clip on disk) and RTSP cameras with an encrypted stored password (D30)."""

from __future__ import annotations

import uuid
from collections.abc import Sequence
from urllib.parse import quote

from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.core.errors import AppError, ConflictError
from backend.app.modules.cameras import repository
from backend.app.modules.cameras.models import Camera
from backend.app.modules.logs import service as audit
from contracts.secret_store import SecretStoreError, decrypt_bytes, encrypt_bytes

CAMERA_ENTITY = "camera"
FILE_KIND = "file"
RTSP_KIND = "rtsp"
LOGIN_FIELDS = ("username", "password")


async def exists(session: AsyncSession, site_id: uuid.UUID, camera_id: uuid.UUID) -> bool:
    return await repository.get(session, site_id, camera_id) is not None


async def enabled_ids(session: AsyncSession, ids: list[uuid.UUID]) -> set[uuid.UUID]:
    """The cameras among `ids` that are switched on (vision watches only these)."""
    return await repository.enabled_ids(session, ids) if ids else set()


async def list_all(session: AsyncSession, site_id: uuid.UUID) -> Sequence[Camera]:
    return await repository.list_all(session, site_id)


async def count(session: AsyncSession) -> int:
    """Cameras added and not removed, on the whole PC."""
    return await repository.count(session)


async def removed_ids(session: AsyncSession, site_id: uuid.UUID) -> set[uuid.UUID]:
    return await repository.removed_ids(session, site_id)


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


async def create_rtsp_camera(
    session: AsyncSession,
    site_id: uuid.UUID,
    name: str,
    *,
    host: str,
    port: int,
    main_path: str,
    sub_path: str,
    username: str,
    password: str,
    enabled: bool = False,
    actor_label: str,
    actor_user_id: uuid.UUID | None = None,
) -> Camera:
    """Store an RTSP camera. The password is encrypted; the audit row holds no login, address or password."""
    name = name.strip()
    if not name or not host.strip():
        raise AppError("A camera needs a name and an address.")
    camera = Camera(
        site_id=site_id,
        name=name,
        source_kind=RTSP_KIND,
        enabled=enabled,
        host=host.strip(),
        port=port,
        main_path=main_path,
        sub_path=sub_path,
        username=username,
        password_enc=encrypt_bytes(password.encode("utf-8")),
    )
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
        new_value={"name": camera.name, "source_kind": RTSP_KIND, "enabled": enabled},
    )
    return camera


async def update_login(
    session: AsyncSession,
    site_id: uuid.UUID,
    camera_id: uuid.UUID,
    *,
    username: str | None = None,
    password: str | None = None,
    actor_label: str,
    actor_user_id: uuid.UUID | None = None,
) -> Camera:
    """Change the stored login. The audit row names the fields changed, never their values."""
    camera = await repository.get(session, site_id, camera_id)
    if camera is None or camera.source_kind != RTSP_KIND:
        raise AppError("That camera has no stored login.")
    changed: list[str] = []
    if username is not None:
        camera.username = username
        changed.append("username")
    if password is not None:
        camera.password_enc = encrypt_bytes(password.encode("utf-8"))
        changed.append("password")
    if not changed:
        raise AppError("Nothing to change.")
    await session.flush()
    await audit.record(
        session,
        action="camera.update_login",
        entity_type=CAMERA_ENTITY,
        entity_id=str(camera.id),
        actor_user_id=actor_user_id,
        actor_label=actor_label,
        site_id=site_id,
        new_value={"changed": changed},
    )
    return camera


def stream_url(camera: Camera, which: str = "sub") -> str:
    """Internal only: the RTSP address with the login, for the go2rtc config tool. Never log or return it."""
    if camera.source_kind != RTSP_KIND or camera.password_enc is None or camera.host is None:
        raise AppError("That camera has no stream address.")
    try:
        password = decrypt_bytes(camera.password_enc).decode("utf-8")
    except SecretStoreError as exc:
        raise AppError("The stored camera password cannot be read.") from exc
    path = camera.main_path if which == "main" else camera.sub_path
    login = f"{quote(camera.username or '', safe='')}:{quote(password, safe='')}"
    return f"rtsp://{login}@{camera.host}:{camera.port}{path or ''}"


async def update_stream(
    session: AsyncSession,
    camera: Camera,
    *,
    host: str,
    port: int,
    main_path: str,
    sub_path: str,
    actor_label: str,
) -> bool:
    """Change the stream address fields. Returns True if anything changed. The audit row names the fields."""
    wanted = {"host": host, "port": port, "main_path": main_path, "sub_path": sub_path}
    changed = [k for k, v in wanted.items() if getattr(camera, k) != v]
    if not changed:
        return False
    for key in changed:
        setattr(camera, key, wanted[key])
    await session.flush()
    await audit.record(
        session,
        action="camera.update_stream",
        entity_type=CAMERA_ENTITY,
        entity_id=str(camera.id),
        actor_label=actor_label,
        site_id=camera.site_id,
        new_value={"changed": changed},
    )
    return True


def password_matches(camera: Camera, password: str) -> bool:
    """True when the stored password equals `password`. For the importer, so it can skip unchanged cameras."""
    if camera.password_enc is None:
        return False
    try:
        return decrypt_bytes(camera.password_enc).decode("utf-8") == password
    except SecretStoreError:
        return False


async def name_of(session: AsyncSession, camera_id: uuid.UUID) -> str | None:
    return await repository.name_of(session, camera_id)
