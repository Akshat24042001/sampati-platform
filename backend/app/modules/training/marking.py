"""Marks, uploaded pictures and accuracy checks for training pictures (D48). All audited."""

from __future__ import annotations

import asyncio
import uuid

from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.core.errors import AppError, ConflictError, NotFoundError
from backend.app.core.security import utcnow
from backend.app.modules.logs import service as audit
from backend.app.modules.settings import service as settings_service
from backend.app.modules.settings.service import Actor
from backend.app.modules.training import repository, service
from backend.app.modules.training.models import TrainingCheck, TrainingLabel, TrainingSample
from backend.app.modules.training.schemas import LabelIn, SampleOut
from contracts.training import Rect, SampleBox

BYTES_PER_MB = 1024 * 1024
JPEG_START = b"\xff\xd8\xff"
PNG_START = b"\x89PNG\r\n\x1a\n"
NOT_PICTURE = "Only JPEG or PNG pictures can be uploaded."
NO_ITEM = "That safety kit item was not found."
WHOLE = Rect(x1=0.0, y1=0.0, x2=1.0, y2=1.0)


def image_kind(data: bytes) -> str | None:
    """File ending for a JPEG or PNG picture, from its first bytes; None for anything else."""
    if data.startswith(JPEG_START):
        return "jpg"
    return "png" if data.startswith(PNG_START) else None


async def upload_limit(session: AsyncSession, site_id: uuid.UUID) -> int:
    value, _ = await settings_service.effective(session, site_id, service.UPLOAD_MB_KEY)
    return int(value or 0) * BYTES_PER_MB


async def set_label(
    session: AsyncSession,
    site_id: uuid.UUID,
    sample_id: uuid.UUID,
    body: LabelIn,
    *,
    actor: str,
    actor_id: uuid.UUID,
) -> SampleOut:
    """Mark one item on one picture Yes, No or Can't tell; None takes the mark away."""
    row = await repository.sample(session, site_id, sample_id)
    if row is None:
        raise NotFoundError(service.NO_SAMPLE)
    if not await service.items_exist(session, site_id, [body.item_id]):
        raise NotFoundError(NO_ITEM)
    mark = await repository.label(session, row.id, body.item_id)
    old = None if mark is None else mark.value
    if body.value is None:
        if mark is not None:
            await session.delete(mark)
    elif mark is None:
        await repository.add(
            session, TrainingLabel(sample_id=row.id, item_id=body.item_id, value=body.value, marked_by=actor)
        )
    else:
        mark.value, mark.marked_by, mark.marked_at = body.value, actor, utcnow()
    await session.flush()
    if old != body.value:
        await audit.record(
            session,
            action="training_label.set",
            entity_type=service.SAMPLE,
            entity_id=str(row.id),
            actor_label=actor,
            actor_user_id=actor_id,
            site_id=site_id,
            old_value={"item_id": str(body.item_id), "value": old},
            new_value={"item_id": str(body.item_id), "value": body.value},
        )
    return (await service.sample_outs(session, [row]))[0]


async def upload(
    session: AsyncSession,
    site_id: uuid.UUID,
    collection_id: uuid.UUID,
    data: bytes,
    *,
    actor: str,
    actor_id: uuid.UUID,
) -> SampleOut:
    """Save one uploaded picture of one person into an upload collection."""
    collection = await service.get_collection(session, site_id, collection_id)
    if collection.camera_id is not None:
        raise ConflictError(service.NOT_UPLOAD)
    kind = image_kind(data)
    if kind is None:
        raise AppError(NOT_PICTURE, service.REFUSED)
    limit = await upload_limit(session, site_id)
    if len(data) > limit:
        raise AppError(f"A picture can be at most {limit // BYTES_PER_MB} MB.", service.REFUSED)
    if (await repository.sample_counts(session, site_id)).get(collection.id, 0) >= collection.max_pictures:
        raise ConflictError(service.FULL)
    sample_id = uuid.uuid4()
    rel = f"{collection.id}/{sample_id}.{kind}"
    path = service.root() / rel
    await asyncio.to_thread(path.parent.mkdir, parents=True, exist_ok=True)
    await asyncio.to_thread(path.write_bytes, data)
    row = TrainingSample(
        id=sample_id,
        site_id=site_id,
        collection_id=collection.id,
        camera_id=None,
        taken_at=utcnow(),
        path=rel,
        box=SampleBox(cut=WHOLE).model_dump(),
        source="upload",
    )
    await repository.add(session, row)
    await audit.record(
        session,
        action="training_sample.upload",
        entity_type=service.SAMPLE,
        entity_id=str(row.id),
        actor_label=actor,
        actor_user_id=actor_id,
        site_id=site_id,
        new_value={"collection_id": str(collection.id), "bytes": len(data)},
    )
    return (await service.sample_outs(session, [row]))[0]


async def request_check(
    session: AsyncSession, site_id: uuid.UUID, *, actor: str, actor_id: uuid.UUID
) -> TrainingCheck:
    """A check for vision to run on every marked picture on its next poll."""
    if not await repository.samples(session, site_id, None, marked_only=True):
        raise AppError(service.NO_MARKS, service.REFUSED)
    row = TrainingCheck(site_id=site_id, status=service.PENDING, created_by=actor)
    await repository.add(session, row)
    await audit.record(
        session,
        action="training_check.create",
        entity_type=service.CHECK,
        entity_id=str(row.id),
        actor_label=actor,
        actor_user_id=actor_id,
        site_id=site_id,
    )
    return row


async def get_check(session: AsyncSession, site_id: uuid.UUID, check_id: uuid.UUID) -> TrainingCheck:
    row = await repository.check(session, site_id, check_id)
    if row is None:
        raise NotFoundError(service.NO_CHECK)
    return row


async def apply_best(session: AsyncSession, site_id: uuid.UUID, check_id: uuid.UUID, actor: Actor) -> float:
    """Set the site safety kit level (ppe.min_score) to the check's best level. The ppe module has one
    level for every item, so there is nothing per item to set. The settings service audits it."""
    row = await get_check(session, site_id, check_id)
    result = service.check_out(row).result
    if result is None:
        raise ConflictError(service.NOT_DONE)
    await settings_service.set_value(
        session, actor, service.SCORE_KEY, "site", None, result.best_level, f"training check {row.id}"
    )
    return result.best_level
