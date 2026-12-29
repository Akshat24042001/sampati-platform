"""What a person held to some cameras can reach (D69). Everything else answers "not found"."""

from __future__ import annotations

import uuid

from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.core.errors import NotFoundError
from backend.app.modules.access.principal import Principal
from backend.app.modules.settings import service as settings_service
from backend.app.modules.zones import service as zones

NO_CAMERA = "That camera was not found."
Subjects = frozenset[uuid.UUID] | None


async def subjects(session: AsyncSession, principal: Principal) -> Subjects:
    """Zone keys and camera ids this person may see. None means all of them. A zone that another,
    hidden camera also watches is left out: its alert picture could come from that camera."""
    if principal.cameras is None:
        return None
    site_id = await settings_service.require_site(session)
    return principal.cameras | await zones.keys_within(session, site_id, principal.cameras)


def check_camera(principal: Principal, camera_id: uuid.UUID) -> None:
    if not principal.sees(camera_id):
        raise NotFoundError(NO_CAMERA)
