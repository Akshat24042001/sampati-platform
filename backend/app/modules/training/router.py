"""Training pictures routes (D48). Owner only (`training.manage`). Pictures are never cached."""

from __future__ import annotations

import asyncio
import uuid
from pathlib import Path
from typing import Annotated

from fastapi import APIRouter, Depends, Request, Response, status
from fastapi.responses import FileResponse, JSONResponse
from sqlalchemy.ext.asyncio import AsyncSession
from starlette.background import BackgroundTask

from backend.app.core.deps import db_session
from backend.app.core.errors import AppError
from backend.app.core.responses import Envelope, ok
from backend.app.modules.access.deps import Principal, require_permission
from backend.app.modules.access.permissions import OWNER, TRAINING_MANAGE
from backend.app.modules.settings import service as settings_service
from backend.app.modules.settings.service import Actor
from backend.app.modules.training import export, marking, service
from backend.app.modules.training.schemas import (
    AppliedOut,
    CheckOut,
    CollectionIn,
    CollectionOut,
    LabelIn,
    SampleOut,
)

router = APIRouter(prefix="/training", tags=["training"])

Owner = Annotated[Principal, Depends(require_permission(TRAINING_MANAGE))]
Db = Annotated[AsyncSession, Depends(db_session, scope="function")]
NO_STORE = {"Cache-Control": "no-store"}
MEDIA = {".jpg": "image/jpeg", ".png": "image/png"}
ZIP = "application/zip"
BINARY = {"schema": {"type": "string", "format": "binary"}}
PICTURE_BODY = {"requestBody": {"required": True, "content": dict.fromkeys(MEDIA.values(), BINARY)}}


async def _site(session: AsyncSession) -> uuid.UUID:
    return await settings_service.require_site(session)


async def _collection_out(
    session: AsyncSession, site_id: uuid.UUID, collection_id: uuid.UUID
) -> CollectionOut:
    return next(c for c in await service.list_collections(session, site_id) if c.id == collection_id)


@router.get("/collections", response_model=Envelope[list[CollectionOut]])
async def list_collections(_: Owner, session: Db) -> JSONResponse:
    return ok(await service.list_collections(session, await _site(session)))


@router.post("/collections", response_model=Envelope[CollectionOut], status_code=status.HTTP_201_CREATED)
async def create_collection(body: CollectionIn, owner: Owner, session: Db) -> JSONResponse:
    site_id = await _site(session)
    row = await service.create_collection(
        session, site_id, body, actor=owner.username, actor_id=owner.user_id
    )
    return ok(await _collection_out(session, site_id, row.id), status.HTTP_201_CREATED)


@router.post("/collections/{collection_id}/stop", response_model=Envelope[CollectionOut])
async def stop_collection(collection_id: uuid.UUID, owner: Owner, session: Db) -> JSONResponse:
    site_id = await _site(session)
    await service.stop_collection(
        session, site_id, collection_id, actor=owner.username, actor_id=owner.user_id
    )
    return ok(await _collection_out(session, site_id, collection_id))


@router.get("/collections/{collection_id}/samples", response_model=Envelope[list[SampleOut]])
async def list_samples(collection_id: uuid.UUID, _: Owner, session: Db) -> JSONResponse:
    return ok(await service.list_samples(session, await _site(session), collection_id))


async def _read_capped(request: Request, limit: int) -> bytes:
    body = bytearray()
    async for chunk in request.stream():
        body.extend(chunk)
        if len(body) > limit:
            raise AppError(f"A picture can be at most {limit // marking.BYTES_PER_MB} MB.", service.REFUSED)
    return bytes(body)


@router.post(
    "/collections/{collection_id}/pictures",
    response_model=Envelope[SampleOut],
    status_code=status.HTTP_201_CREATED,
    openapi_extra=PICTURE_BODY,
)
async def upload_picture(
    collection_id: uuid.UUID, request: Request, owner: Owner, session: Db
) -> JSONResponse:
    """One JPEG or PNG of one person as the raw request body (no form fields)."""
    site_id = await _site(session)
    data = await _read_capped(request, await marking.upload_limit(session, site_id))
    out = await marking.upload(
        session, site_id, collection_id, data, actor=owner.username, actor_id=owner.user_id
    )
    return ok(out, status.HTTP_201_CREATED)


@router.get(
    "/samples/{sample_id}/picture",
    response_model=None,
    responses={200: {"content": dict.fromkeys(MEDIA.values(), BINARY)}},
)
async def sample_picture(sample_id: uuid.UUID, owner: Owner, session: Db) -> Response:
    """The unblurred cut-out. Owner only, never cached, every view audited."""
    path = await service.picture_file(
        session, await _site(session), sample_id, actor=owner.username, actor_id=owner.user_id
    )
    body = await asyncio.to_thread(path.read_bytes)
    return Response(body, media_type=MEDIA.get(path.suffix, MEDIA[".jpg"]), headers=NO_STORE)


@router.put("/samples/{sample_id}/labels", response_model=Envelope[SampleOut])
async def set_label(sample_id: uuid.UUID, body: LabelIn, owner: Owner, session: Db) -> JSONResponse:
    out = await marking.set_label(
        session, await _site(session), sample_id, body, actor=owner.username, actor_id=owner.user_id
    )
    return ok(out)


@router.post("/checks", response_model=Envelope[CheckOut], status_code=status.HTTP_201_CREATED)
async def request_check(owner: Owner, session: Db) -> JSONResponse:
    row = await marking.request_check(
        session, await _site(session), actor=owner.username, actor_id=owner.user_id
    )
    await session.refresh(row)
    return ok(service.check_out(row), status.HTTP_201_CREATED)


@router.get("/checks/{check_id}", response_model=Envelope[CheckOut])
async def get_check(check_id: uuid.UUID, _: Owner, session: Db) -> JSONResponse:
    return ok(service.check_out(await marking.get_check(session, await _site(session), check_id)))


@router.get("/checks", response_model=Envelope[list[CheckOut]])
async def latest_check(_: Owner, session: Db) -> JSONResponse:
    """The newest check, as a list of none or one."""
    row = await service.latest_check(session, await _site(session))
    return ok([] if row is None else [service.check_out(row)])


@router.post("/checks/{check_id}/apply", response_model=Envelope[AppliedOut])
async def apply_best(check_id: uuid.UUID, owner: Owner, session: Db) -> JSONResponse:
    actor = Actor(owner.user_id, owner.username, owner.role == OWNER)
    level = await marking.apply_best(session, await _site(session), check_id, actor)
    return ok(AppliedOut(level=level))


@router.get(
    "/export",
    response_model=None,
    response_class=FileResponse,
    responses={200: {"content": {ZIP: BINARY}}},
)
async def export_zip(owner: Owner, session: Db, collection_id: uuid.UUID | None = None) -> FileResponse:
    """Marked pictures, labels.json and coco.json in one zip. Audited."""
    path: Path = await export.export_zip(
        session, await _site(session), collection_id, actor=owner.username, actor_id=owner.user_id
    )
    await session.commit()
    return FileResponse(
        path,
        media_type=ZIP,
        filename="sampati-training.zip",
        headers=NO_STORE,
        background=BackgroundTask(path.unlink, missing_ok=True),
    )
