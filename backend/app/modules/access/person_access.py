"""Features and cameras per person (D69). The client's admin can only take away from what the role and
the site give, never add. Owners and Admins look after the whole site, so they are not limited here."""

from __future__ import annotations

import uuid
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.core.errors import AppError, ConflictError
from backend.app.modules.access import repository
from backend.app.modules.access.models import User
from backend.app.modules.access.permissions import ADMIN, OWNER
from backend.app.modules.access.principal import LIMITED_ROLES, Principal
from backend.app.modules.access.schemas import AccessChoicesOut, CameraChoice, FeatureChoice
from backend.app.modules.access.service import USER_ENTITY
from backend.app.modules.cameras import service as cameras
from backend.app.modules.features import catalog
from backend.app.modules.features import service as features
from backend.app.modules.logs import service as audit
from backend.app.modules.settings import service as settings_service

OWN_ACCESS = "You cannot change your own access."
NOT_FOR_ROLE = "An Owner always has everything the site has."
NO_CAMERA_LIMIT = "Only a Supervisor or a Viewer can be held to some cameras."
UNKNOWN_FEATURE = "That feature cannot be chosen."
UNKNOWN_CAMERA = "That camera was not found."
REFUSED = 422


def _levels(name: str, permissions: frozenset[str], site: catalog.SiteFeatures) -> list[str]:
    """The lowest level, then each one that changes something for this role on this site."""
    lowest, *rest = catalog.FEATURES[name]
    needed = {
        level
        for permission, (feature, level) in catalog.NEEDS.items()
        if feature == name and permission in permissions
    }
    return [lowest, *(level for level in rest if level in needed and site.has(name, level))]


async def _role_choices(session: AsyncSession, role: str) -> list[FeatureChoice]:
    row = await repository.get_role_by_name(session, role)
    permissions = frozenset(p.permission for p in row.permissions) if row else frozenset()
    site = await features.current(session)
    found = [FeatureChoice(name=n, levels=_levels(n, permissions, site)) for n in catalog.PERSONAL]
    return [choice for choice in found if len(choice.levels) > 1]


async def choices(session: AsyncSession) -> AccessChoicesOut:
    site_id = await settings_service.require_site(session)
    return AccessChoicesOut(
        features={role: await _role_choices(session, role) for role in (ADMIN, *LIMITED_ROLES)},
        camera_roles=list(LIMITED_ROLES),
        cameras=[CameraChoice(id=c.id, name=c.name) for c in await cameras.list_all(session, site_id)],
    )


async def _checked_features(session: AsyncSession, role: str, given: dict[str, str]) -> dict[str, str]:
    allowed = {c.name: c.levels for c in await _role_choices(session, role)}
    for name, level in given.items():
        if level not in allowed.get(name, []):
            raise AppError(UNKNOWN_FEATURE, REFUSED)
    return given


async def _checked_cameras(session: AsyncSession, given: list[uuid.UUID]) -> list[str]:
    if not given:
        return []
    site_id = await settings_service.require_site(session)
    known = {c.id for c in await cameras.list_all(session, site_id)}
    if not set(given) <= known:
        raise AppError(UNKNOWN_CAMERA, REFUSED)
    return sorted({str(c) for c in given})


async def set_access(session: AsyncSession, actor: Principal, user: User, given: dict[str, Any]) -> None:
    """`given` holds only what was sent: `features`, `camera_ids`, or both. None takes the limit away."""
    old: dict[str, Any] = {"features": user.features, "camera_ids": user.camera_ids}
    new = dict(old)
    role = user.role.name
    if "features" in given:
        wanted = given["features"]
        if wanted and role == OWNER:
            raise AppError(NOT_FOR_ROLE, REFUSED)
        new["features"] = await _checked_features(session, role, wanted) if wanted else None
    if "camera_ids" in given:
        wanted = given["camera_ids"]
        if wanted is not None and role not in LIMITED_ROLES:
            raise AppError(NO_CAMERA_LIMIT, REFUSED)
        new["camera_ids"] = None if wanted is None else await _checked_cameras(session, wanted)
    # After a change of role: an Owner has no limits, and only some roles have a camera limit.
    if role == OWNER:
        new["features"] = None
    if role not in LIMITED_ROLES:
        new["camera_ids"] = None
    if new == old:
        return
    if user.id == actor.user_id:
        raise ConflictError(OWN_ACCESS)
    user.features, user.camera_ids = new["features"], new["camera_ids"]
    await session.flush()
    await audit.record(
        session,
        action="user.access",
        entity_type=USER_ENTITY,
        entity_id=str(user.id),
        actor_user_id=actor.user_id,
        actor_label=actor.username,
        old_value={"username": user.username, **old},
        new_value={"username": user.username, **new},
    )
