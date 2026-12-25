"""Camera wizard steps (P3-01): list, save with privacy tick, edit, switch on or off, test."""

from __future__ import annotations

import asyncio
import base64
import uuid
from collections.abc import Sequence
from datetime import UTC, datetime

from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.core.errors import AppError, ConflictError, NotFoundError
from backend.app.modules.cameras import find, repository
from backend.app.modules.cameras.address import on_other_network, own_addresses
from backend.app.modules.cameras.models import Camera
from backend.app.modules.cameras.paths import Ask, Paths, find_paths, onvif_paths
from backend.app.modules.cameras.probe import (
    FailReason,
    Probe,
    ProbeError,
    ProbeResult,
    ProbeTarget,
    pyav_probe,
)
from backend.app.modules.cameras.schemas import (
    CameraCreate,
    CameraTestIn,
    CameraTestOut,
    CameraUpdate,
    FoundCamera,
)
from backend.app.modules.cameras.service import CAMERA_ENTITY, RTSP_KIND, create_rtsp_camera
from backend.app.modules.logs import service as audit
from backend.app.modules.zones import service as zones
from contracts.secret_store import SecretStoreError, decrypt_bytes, encrypt_bytes

UNPROCESSABLE = 422
DEFAULT_RTSP_PORT = 554
PRIVACY_MESSAGE = "Please confirm the camera does not cover toilets, changing rooms or rest areas."
NOT_FOUND_MESSAGE = "That camera was not found."
HAS_ZONES_MESSAGE = "Remove or move its zones first."
EDITABLE_FIELDS = ("name", "host", "port", "main_path", "sub_path", "username")
# The probe that tests replace with a fake. Read at call time, so monkeypatching it works.
probe_fn: Probe = pyav_probe
ask_fn: Ask = onvif_paths
find_fn = find.find_devices


async def list_cameras(session: AsyncSession, site_id: uuid.UUID) -> Sequence[Camera]:
    return await repository.list_all(session, site_id)


async def find_cameras(session: AsyncSession, site_id: uuid.UUID) -> list[FoundCamera]:
    """Devices on this PC's network that answer like a camera or recorder. Changes nothing."""
    saved = {c.host for c in await repository.list_all(session, site_id)}
    return [FoundCamera(host=d.host, name=d.name, added=d.host in saved) for d in await find_fn()]


async def get_camera(session: AsyncSession, site_id: uuid.UUID, camera_id: uuid.UUID) -> Camera:
    camera = await repository.get(session, site_id, camera_id)
    if camera is None:
        raise NotFoundError(NOT_FOUND_MESSAGE)
    return camera


async def _confirm_privacy(
    session: AsyncSession, camera: Camera, *, actor_label: str, actor_user_id: uuid.UUID | None
) -> None:
    """Stamp who confirmed the privacy check and when, and audit it."""
    camera.privacy_confirmed_at = datetime.now(UTC)
    camera.privacy_confirmed_by = actor_label
    await session.flush()
    await audit.record(
        session,
        action="camera.privacy_confirm",
        entity_type=CAMERA_ENTITY,
        entity_id=str(camera.id),
        actor_user_id=actor_user_id,
        actor_label=actor_label,
        site_id=camera.site_id,
        new_value={"privacy_confirmed": True},
    )


def _need_privacy(confirmed: bool) -> None:
    if not confirmed:
        raise AppError(PRIVACY_MESSAGE, UNPROCESSABLE)


async def create_from_wizard(
    session: AsyncSession,
    site_id: uuid.UUID,
    data: CameraCreate,
    *,
    actor_label: str,
    actor_user_id: uuid.UUID,
) -> Camera:
    _need_privacy(data.privacy_confirmed)
    camera = await create_rtsp_camera(
        session,
        site_id,
        data.name,
        host=data.host,
        port=data.port,
        main_path=data.main_path,
        sub_path=data.sub_path,
        username=data.username,
        password=data.password.get_secret_value(),
        enabled=data.enabled,
        actor_label=actor_label,
        actor_user_id=actor_user_id,
    )
    await _confirm_privacy(session, camera, actor_label=actor_label, actor_user_id=actor_user_id)
    return camera


async def edit_camera(
    session: AsyncSession,
    site_id: uuid.UUID,
    camera_id: uuid.UUID,
    data: CameraUpdate,
    *,
    actor_label: str,
    actor_user_id: uuid.UUID,
) -> Camera:
    """Change address fields and login. No password in the request keeps the old one."""
    camera = await get_camera(session, site_id, camera_id)
    if camera.source_kind != RTSP_KIND:
        raise AppError("That camera has no stream address.")
    changed: list[str] = []
    for field in EDITABLE_FIELDS:
        value = getattr(data, field)
        if value is not None and getattr(camera, field) != value:
            setattr(camera, field, value.strip() if isinstance(value, str) else value)
            changed.append(field)
    if data.password is not None:
        camera.password_enc = encrypt_bytes(data.password.get_secret_value().encode("utf-8"))
        changed.append("password")
    if not changed:
        return camera
    try:
        await session.flush()
    except IntegrityError as exc:
        raise ConflictError("A camera with that name already exists.") from exc
    await audit.record(
        session,
        action="camera.update",
        entity_type=CAMERA_ENTITY,
        entity_id=str(camera.id),
        actor_user_id=actor_user_id,
        actor_label=actor_label,
        site_id=site_id,
        new_value={"changed": changed},
    )
    return camera


async def set_enabled(
    session: AsyncSession,
    site_id: uuid.UUID,
    camera_id: uuid.UUID,
    enabled: bool,
    *,
    privacy_confirmed: bool,
    actor_label: str,
    actor_user_id: uuid.UUID,
) -> Camera:
    """Switch a camera on or off. Switching on needs the privacy tick again."""
    camera = await get_camera(session, site_id, camera_id)
    if enabled:
        _need_privacy(privacy_confirmed)
    if camera.enabled != enabled:
        camera.enabled = enabled
        await session.flush()
        await audit.record(
            session,
            action="camera.enable" if enabled else "camera.disable",
            entity_type=CAMERA_ENTITY,
            entity_id=str(camera.id),
            actor_user_id=actor_user_id,
            actor_label=actor_label,
            site_id=site_id,
            new_value={"enabled": enabled},
        )
    if enabled:
        await _confirm_privacy(session, camera, actor_label=actor_label, actor_user_id=actor_user_id)
    return camera


async def delete_camera(
    session: AsyncSession,
    site_id: uuid.UUID,
    camera_id: uuid.UUID,
    *,
    actor_label: str,
    actor_user_id: uuid.UUID,
) -> Camera:
    """Remove a camera from every screen. Refused while a zone is on it. History rows stay."""
    camera = await get_camera(session, site_id, camera_id)
    if await zones.on_camera(session, site_id, camera_id):
        raise ConflictError(HAS_ZONES_MESSAGE)
    camera.enabled = False
    camera.deleted_at = datetime.now(UTC)
    camera.deleted_by = actor_label
    await session.flush()
    await audit.record(
        session,
        action="camera.delete",
        entity_type=CAMERA_ENTITY,
        entity_id=str(camera.id),
        actor_user_id=actor_user_id,
        actor_label=actor_label,
        site_id=site_id,
        old_value={"name": camera.name, "source_kind": camera.source_kind},
    )
    return camera


def _target(camera: Camera | None, data: CameraTestIn) -> ProbeTarget:
    """Address fields from the request, gaps filled from the saved camera (and its stored password)."""
    host = data.host or (camera.host if camera else None)
    username = data.username if data.username is not None else (camera.username if camera else None)
    if data.password is not None:
        password: str | None = data.password.get_secret_value()
    else:
        password = _stored_password(camera) if camera else None
    if not host or username is None or password is None:
        raise AppError("Give the address, username and password to test.", UNPROCESSABLE)
    port = data.port or (camera.port if camera else None) or DEFAULT_RTSP_PORT
    path = data.sub_path if data.sub_path is not None else ((camera.sub_path if camera else None) or "")
    return ProbeTarget(host=host.strip(), port=port, path=path, username=username, password=password)


def _stored_password(camera: Camera) -> str | None:
    if camera.password_enc is None:
        return None
    try:
        return decrypt_bytes(camera.password_enc).decode("utf-8")
    except SecretStoreError as exc:
        raise AppError("The stored camera password cannot be read.") from exc


def _probe(target: ProbeTarget, timeout_s: float) -> tuple[Paths | None, ProbeResult]:
    """Blocking. Without a stream path, look for one."""
    try:
        if not target.path:
            return find_paths(target, timeout_s, probe_fn, ask_fn)
        return None, probe_fn(target, timeout_s)
    except ProbeError as exc:
        silent = exc.reason in (FailReason.UNREACHABLE, FailReason.TIMED_OUT)
        if silent and on_other_network(target.host, own_addresses()):
            raise ProbeError(FailReason.OTHER_NETWORK) from None
        raise


async def test_connection(
    session: AsyncSession,
    site_id: uuid.UUID,
    data: CameraTestIn,
    *,
    timeout_s: float,
    actor_label: str,
    actor_user_id: uuid.UUID,
) -> CameraTestOut:
    """Take one picture, finding the stream path if none was given. The picture is returned, never stored.
    Audit has no address or login."""
    camera = await get_camera(session, site_id, data.camera_id) if data.camera_id else None
    target = _target(camera, data)
    try:
        paths, result = await asyncio.to_thread(_probe, target, timeout_s)
        out = CameraTestOut(
            ok=True,
            codec=result.codec,
            width=result.width,
            height=result.height,
            fps=result.fps,
            sub_path=paths.sub if paths else None,
            main_path=paths.main if paths else None,
            image_base64=base64.b64encode(result.jpeg).decode("ascii"),
        )
    except ProbeError as exc:
        out = CameraTestOut(ok=False, reason=exc.reason.value, message=str(exc))
    await audit.record(
        session,
        action="camera.test",
        entity_type=CAMERA_ENTITY,
        entity_id=str(camera.id) if camera else None,
        actor_user_id=actor_user_id,
        actor_label=actor_label,
        site_id=site_id,
        new_value={"ok": out.ok, "reason": out.reason},
    )
    return out
