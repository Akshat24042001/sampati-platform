"""Zone routes (P3-06). Edits go to the draft version only. Publishing is a separate step."""

from __future__ import annotations

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Query, status
from fastapi.responses import JSONResponse
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.core.deps import db_session
from backend.app.core.responses import Envelope, ok
from backend.app.modules.access.deps import Principal, require_permission
from backend.app.modules.access.permissions import CAMERAS_VIEW, ZONES_MANAGE
from backend.app.modules.settings import service as settings_service
from backend.app.modules.zones import purposes, service
from backend.app.modules.zones.models import Zone
from backend.app.modules.zones.schemas import (
    MAX_TYPICAL_DAYS,
    FeetOut,
    TypicalOut,
    ZoneIn,
    ZoneOut,
    ZonePatch,
    ZonesOut,
)
from contracts.vision import Point

router = APIRouter(prefix="/zones", tags=["zones"])

View = Annotated[Principal, Depends(require_permission(CAMERAS_VIEW))]
Manage = Annotated[Principal, Depends(require_permission(ZONES_MANAGE))]
Db = Annotated[AsyncSession, Depends(db_session)]
DEFAULT_TYPICAL_DAYS = 7


async def _out(session: AsyncSession, site_id: uuid.UUID, row: Zone) -> ZoneOut:
    return ZoneOut.of(row, await purposes.purpose_of(session, site_id, row))


@router.get("", response_model=Envelope[ZonesOut])
async def list_zones(camera_id: uuid.UUID, _: View, session: Db) -> JSONResponse:
    site_id = await settings_service.require_site(session)
    version, zones = await service.view(session, site_id, camera_id)
    found = await service.purposes_of(session, site_id, zones)
    return ok(
        ZonesOut(
            version=version.number if version else None,
            is_draft=version is not None and version.status == "draft",
            zones=[ZoneOut.of(z, found[z.zone_key]) for z in zones],
        )
    )


@router.get("/{zone_key}/typical", response_model=Envelope[TypicalOut])
async def typical_people(
    zone_key: uuid.UUID,
    _: View,
    session: Db,
    days: Annotated[int, Query(ge=1, le=MAX_TYPICAL_DAYS)] = DEFAULT_TYPICAL_DAYS,
) -> JSONResponse:
    site_id = await settings_service.require_site(session)
    return ok(await purposes.typical(session, site_id, zone_key, days))


@router.get("/feet", response_model=Envelope[FeetOut])
async def recent_feet(camera_id: uuid.UUID, _: View, session: Db) -> JSONResponse:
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
