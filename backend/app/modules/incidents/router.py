"""Incidents API (R29 to R31). Changes accept an `Idempotency-Key` header."""

from __future__ import annotations

import asyncio
import uuid
from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, Depends, Header, Path, Query, Request, Response
from fastapi.responses import JSONResponse
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.core.deps import db_session
from backend.app.core.paging import Page, PageParams, make_page, page_params
from backend.app.core.responses import Envelope, ok
from backend.app.modules.access import reach
from backend.app.modules.access.deps import Principal, require_permission
from backend.app.modules.access.permissions import INCIDENTS_ACT, INCIDENTS_VIEW
from backend.app.modules.cameras import service as cameras
from backend.app.modules.incidents import service
from backend.app.modules.incidents.models import Incident
from backend.app.modules.incidents.repository import IncidentFilter
from backend.app.modules.incidents.schemas import IncidentOut, MarkIn, StripPictureOut

router = APIRouter(prefix="/incidents", tags=["incidents"])

View = Annotated[Principal, Depends(require_permission(INCIDENTS_VIEW))]
Act = Annotated[Principal, Depends(require_permission(INCIDENTS_ACT))]
Db = Annotated[AsyncSession, Depends(db_session, scope="function")]
IMAGE_TYPE = "image/jpeg"
MAX_QUERY = 100
IdempotencyKey = Annotated[str | None, Header(alias="Idempotency-Key", max_length=200)]


async def _out(session: AsyncSession, row: Incident) -> IncidentOut:
    out = IncidentOut.model_validate(row)
    if row.measure == "camera_health":
        out.subject_name = await cameras.name_of(session, row.subject_id)
    return out


def _ip(request: Request) -> str | None:
    return request.client.host if request.client else None


@router.get("", response_model=Envelope[Page[IncidentOut]])
async def list_incidents(
    principal: View,
    session: Db,
    params: Annotated[PageParams, Depends(page_params)],
    status: str | None = None,
    severity: str | None = None,
    subject_id: uuid.UUID | None = None,
    date_from: datetime | None = None,
    date_to: datetime | None = None,
    q: Annotated[str | None, Query(max_length=MAX_QUERY)] = None,
) -> JSONResponse:
    """`q` finds incidents whose zone or rule name contains it, across all pages."""
    seen = await reach.subjects(session, principal)
    filters = IncidentFilter(status, severity, subject_id, date_from, date_to, seen)
    rows, total = await service.list_incidents(session, params, filters, q)
    return ok(make_page([await _out(session, r) for r in rows], total=total, params=params))


@router.get("/{incident_id}", response_model=Envelope[IncidentOut])
async def get_incident(incident_id: uuid.UUID, principal: View, session: Db) -> JSONResponse:
    return ok(await _out(session, await service.get_incident(session, incident_id, principal)))


@router.get(
    "/{incident_id}/snapshot",
    response_model=None,
    responses={200: {"content": {IMAGE_TYPE: {"schema": {"type": "string", "format": "binary"}}}}},
)
async def snapshot(incident_id: uuid.UUID, principal: View, session: Db) -> Response:
    """The blurred picture saved when the incident opened. Needs login and `incidents.view`."""
    path = await service.snapshot_file(session, incident_id, principal)
    body = await asyncio.to_thread(path.read_bytes)
    return Response(body, media_type=IMAGE_TYPE, headers={"Cache-Control": "private, max-age=3600"})


@router.get("/{incident_id}/strip", response_model=Envelope[list[StripPictureOut]])
async def strip(incident_id: uuid.UUID, principal: View, session: Db) -> JSONResponse:
    """The pictures over the waiting time, start to alert (A-11). Empty for older alerts."""
    rows = await service.strip(session, incident_id, principal)
    return ok([StripPictureOut.model_validate(r) for r in rows])


@router.get(
    "/{incident_id}/strip/{position}",
    response_model=None,
    responses={200: {"content": {IMAGE_TYPE: {"schema": {"type": "string", "format": "binary"}}}}},
)
async def strip_picture(
    incident_id: uuid.UUID, position: Annotated[int, Path(ge=0)], principal: View, session: Db
) -> Response:
    """One blurred strip picture. Needs login and `incidents.view`."""
    path = await service.strip_file(session, incident_id, position, principal)
    body = await asyncio.to_thread(path.read_bytes)
    return Response(body, media_type=IMAGE_TYPE, headers={"Cache-Control": "private, max-age=3600"})


@router.post("/{incident_id}/acknowledge", response_model=Envelope[IncidentOut])
async def acknowledge(
    incident_id: uuid.UUID, principal: Act, session: Db, request: Request, key: IdempotencyKey = None
) -> JSONResponse:
    row = await service.acknowledge(
        session, principal, incident_id, idempotency_key=key, source_ip=_ip(request)
    )
    return ok(await _out(session, row))


@router.post("/{incident_id}/resolve", response_model=Envelope[IncidentOut])
async def resolve(
    incident_id: uuid.UUID, principal: Act, session: Db, request: Request, key: IdempotencyKey = None
) -> JSONResponse:
    row = await service.resolve(session, principal, incident_id, idempotency_key=key, source_ip=_ip(request))
    return ok(await _out(session, row))


@router.post("/{incident_id}/mark", response_model=Envelope[IncidentOut])
async def mark(
    incident_id: uuid.UUID,
    body: MarkIn,
    principal: Act,
    session: Db,
    request: Request,
    key: IdempotencyKey = None,
) -> JSONResponse:
    row = await service.mark(
        session, principal, incident_id, body.mark, idempotency_key=key, source_ip=_ip(request)
    )
    return ok(await _out(session, row))
