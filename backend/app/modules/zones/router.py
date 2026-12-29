"""Zone routes (P3-06). Edits go to the draft version only. Publishing is a separate step."""

from __future__ import annotations

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, status
from fastapi.responses import JSONResponse
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.core.deps import db_session
from backend.app.core.responses import Envelope, ok
from backend.app.modules.access import reach
from backend.app.modules.access.deps import Principal, require_permission
from backend.app.modules.access.permissions import CAMERAS_VIEW, ZONES_MANAGE
from backend.app.modules.settings import service as settings_service
from backend.app.modules.zones import kinds, service
from backend.app.modules.zones.models import Zone
from backend.app.modules.zones.schemas import FeetOut, ZoneIn, ZoneOut, ZonePatch, ZonesOut
from contracts.vision import IGNORE_KIND, Point

router = APIRouter(prefix="/zones", tags=["zones"])

View = Annotated[Principal, Depends(require_permission(CAMERAS_VIEW))]
Manage = Annotated[Principal, Depends(require_permission(ZONES_MANAGE))]
Db = Annotated[AsyncSession, Depends(db_session, scope="function")]


async def _out(session: AsyncSession, site_id: uuid.UUID, row: Zone) -> ZoneOut:
    return ZoneOut.of(row, await kinds.kind_of(session, site_id, row) == IGNORE_KIND)


@router.get("", response_model=Envelope[ZonesOut])
async def list_zones(camera_id: uuid.UUID, principal: View, session: Db) -> JSONResponse:
    reach.check_camera(principal, camera_id)
    site_id = await settings_service.require_site(session)
    version, zones = await service.view(session, site_id, camera_id)
    found = await service.kinds_of(session, site_id, zones)
    return ok(
        ZonesOut(
            version=version.number if version else None,
            is_draft=version is not None and version.status == "draft",
            zones=[ZoneOut.of(z, found[z.zone_key] == IGNORE_KIND) for z in zones],
        )
    )


@router.get("/feet", response_model=Envelope[FeetOut])
async def recent_feet(camera_id: uuid.UUID, principal: View, session: Db) -> JSONResponse:
    reach.check_camera(principal, camera_id)
    rows = await service.feet(session, await settings_service.require_site(session), camera_id)
    return ok(FeetOut(points=[Point(x=min(max(r.x, 0.0), 1.0), y=min(max(r.y, 0.0), 1.0)) for r in rows]))


@router.post("", response_model=Envelope[ZoneOut], status_code=status.HTTP_201_CREATED)
async def create_zone(body: ZoneIn, principal: Manage, session: Db) -> JSONResponse:
    site_id = await settings_service.require_site(session)
    row = await service.create_in_draft(
        session, site_id, body, actor_label=principal.username, actor_user_id=principal.user_id
    )
    return ok(await _out(session, site_id, row), status.HTTP_201_CREATED)


@router.patch("/{zone_id}", response_model=Envelope[ZoneOut])
async def update_zone(zone_id: uuid.UUID, body: ZonePatch, principal: Manage, session: Db) -> JSONResponse:
    site_id = await settings_service.require_site(session)
    row = await service.update_in_draft(
        session, site_id, zone_id, body, actor_label=principal.username, actor_user_id=principal.user_id
    )
    return ok(await _out(session, site_id, row))


@router.delete("/{zone_id}", response_model=Envelope[None])
async def delete_zone(zone_id: uuid.UUID, principal: Manage, session: Db) -> JSONResponse:
    await service.delete_in_draft(
        session,
        await settings_service.require_site(session),
        zone_id,
        actor_label=principal.username,
        actor_user_id=principal.user_id,
    )
    return ok(None)
