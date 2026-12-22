"""Training pictures (D48), Owner only. Every change, view and export writes an audit entry.

Collections are camera windows (vision saves the cut-outs) or bins for uploaded pictures. Past
footage cannot be collected: Sampati has no recorder access by rule. Nothing here talks to vision;
vision polls the collection and check rows.
"""

from __future__ import annotations

import uuid
from collections.abc import Sequence
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.core.config import ROOT_DIR
from backend.app.core.errors import AppError, ConflictError, NotFoundError
from backend.app.core.security import utcnow
from backend.app.modules.cameras import service as cameras
from backend.app.modules.logs import service as audit
from backend.app.modules.ppe import service as ppe
from backend.app.modules.settings import service as settings_service
from backend.app.modules.training import repository
from backend.app.modules.training.models import TrainingCheck, TrainingCollection, TrainingSample
from backend.app.modules.training.schemas import (
    CheckOut,
    CollectionIn,
    CollectionOut,
    CollectionStatus,
    SampleOut,
)
from contracts.training import CheckResult, LabelValue, SampleBox, training_root

COLLECTION = "training_collection"
SAMPLE = "training_sample"
CHECK = "training_check"
PENDING = "pending"
REFUSED = 422
EVERY_KEY = "training.every_seconds"
MAX_KEY = "training.max_pictures"
KEEP_KEY = "training.keep_days"
UPLOAD_MB_KEY = "training.upload_max_mb"
SCORE_KEY = "ppe.min_score"
UPLOAD_NAME = "Uploaded pictures"
NO_COLLECTION = "That collection was not found."
NO_SAMPLE = "That picture was not found."
NO_CHECK = "That check was not found."
NEEDS_END = "Choose when collecting ends."
END_IN_PAST = "The end time must be later than the start and later than now."
NOT_RUNNING = "This collection has already finished."
FULL = "This collection already has its most pictures."
NOT_UPLOAD = "Pictures can only be uploaded into a collection without a camera."
NO_MARKS = "Mark some pictures with Yes or No first."
NOT_DONE = "This check has not finished."


def root() -> Path:
    return training_root(ROOT_DIR)


def status_of(row: TrainingCollection, now: datetime) -> CollectionStatus:
    if row.camera_id is None:
        return "uploads"
    if row.ends_at is not None and now >= row.ends_at:
        return "finished"
    return "waiting" if row.starts_at is not None and now < row.starts_at else "collecting"


async def _setting(session: AsyncSession, site_id: uuid.UUID, key: str) -> int:
    value, _ = await settings_service.effective(session, site_id, key)
    return int(value or 0)


async def list_collections(session: AsyncSession, site_id: uuid.UUID) -> list[CollectionOut]:
    rows = await repository.collections(session, site_id)
    pictures = await repository.sample_counts(session, site_id)
    marked = await repository.marked_counts(session, site_id)
    now = utcnow()
    return [
        CollectionOut(
            id=r.id,
            name=r.name,
            camera_id=r.camera_id,
            camera_name=None if r.camera_id is None else await cameras.name_of(session, r.camera_id),
            starts_at=r.starts_at,
            ends_at=r.ends_at,
            every_seconds=r.every_seconds,
            max_pictures=r.max_pictures,
            pictures=pictures.get(r.id, 0),
            marked=marked.get(r.id, 0),
            status=status_of(r, now),
            created_by=r.created_by,
            created_at=r.created_at,
        )
        for r in rows
    ]


def _value(row: TrainingCollection) -> dict[str, Any]:
    stamp = {k: None if v is None else v.isoformat() for k, v in (("s", row.starts_at), ("e", row.ends_at))}
    return {
        "name": row.name,
        "camera_id": None if row.camera_id is None else str(row.camera_id),
        "starts_at": stamp["s"],
        "ends_at": stamp["e"],
        "every_seconds": row.every_seconds,
        "max_pictures": row.max_pictures,
    }


async def _window(
    session: AsyncSession, site_id: uuid.UUID, body: CollectionIn, now: datetime
) -> tuple[str, datetime | None, datetime | None]:
    """Name, start and end. Upload bins have no window; camera windows must end in the future."""
    if body.camera_id is None:
        return (body.name or "").strip() or UPLOAD_NAME, None, None
    if not await cameras.exists(session, site_id, body.camera_id):
        raise NotFoundError("That camera was not found.")
    if body.ends_at is None:
        raise AppError(NEEDS_END, REFUSED)
    starts = body.starts_at or now
    if body.ends_at <= max(starts, now):
        raise AppError(END_IN_PAST, REFUSED)
    camera = await cameras.name_of(session, body.camera_id) or ""
    return (body.name or "").strip() or f"{camera} {starts.date().isoformat()}".strip(), starts, body.ends_at


async def create_collection(
    session: AsyncSession, site_id: uuid.UUID, body: CollectionIn, *, actor: str, actor_id: uuid.UUID
) -> TrainingCollection:
    now = utcnow()
    name, starts, ends = await _window(session, site_id, body, now)
    most = await _setting(session, site_id, MAX_KEY)
    if body.max_pictures is not None and body.max_pictures > most:
        raise AppError(f"A collection can keep at most {most} pictures.", REFUSED)
    row = TrainingCollection(
        site_id=site_id,
        name=name,
        camera_id=body.camera_id,
        starts_at=starts,
        ends_at=ends,
        every_seconds=body.every_seconds or await _setting(session, site_id, EVERY_KEY),
        max_pictures=body.max_pictures or most,
        created_by=actor,
        created_at=now,
    )
    await repository.add(session, row)
    await audit.record(
        session,
        action="training_collection.create",
        entity_type=COLLECTION,
        entity_id=str(row.id),
        actor_label=actor,
        actor_user_id=actor_id,
        site_id=site_id,
        new_value=_value(row),
    )
    return row


async def get_collection(
    session: AsyncSession, site_id: uuid.UUID, collection_id: uuid.UUID
) -> TrainingCollection:
    row = await repository.collection(session, site_id, collection_id)
    if row is None:
        raise NotFoundError(NO_COLLECTION)
    return row


async def stop_collection(
    session: AsyncSession, site_id: uuid.UUID, collection_id: uuid.UUID, *, actor: str, actor_id: uuid.UUID
) -> TrainingCollection:
    row = await get_collection(session, site_id, collection_id)
    now = utcnow()
    if status_of(row, now) not in ("waiting", "collecting"):
        raise ConflictError(NOT_RUNNING)
    old = _value(row)
    row.ends_at = now
    await session.flush()
    await audit.record(
        session,
        action="training_collection.stop",
        entity_type=COLLECTION,
        entity_id=str(row.id),
        actor_label=actor,
        actor_user_id=actor_id,
        site_id=site_id,
        old_value=old,
        new_value=_value(row),
    )
    return row


async def sample_outs(session: AsyncSession, rows: Sequence[TrainingSample]) -> list[SampleOut]:
    marks: dict[uuid.UUID, dict[str, LabelValue]] = {r.id: {} for r in rows}
    for label in await repository.labels_of(session, [r.id for r in rows]):
        marks[label.sample_id][str(label.item_id)] = label.value  # type: ignore[assignment]
    return [
        SampleOut(
            id=r.id,
            collection_id=r.collection_id,
            taken_at=r.taken_at,
            source=r.source,  # type: ignore[arg-type]
            zone_key=r.zone_key,
            labels=marks[r.id],
        )
        for r in rows
    ]


async def list_samples(
    session: AsyncSession, site_id: uuid.UUID, collection_id: uuid.UUID
) -> list[SampleOut]:
    await get_collection(session, site_id, collection_id)
    return await sample_outs(session, await repository.samples(session, site_id, collection_id))


def file_of(row: TrainingSample) -> Path | None:
    """The cut-out file, only ever inside the training folder."""
    base = root()
    path = (base / row.path).resolve()
    return path if path.is_relative_to(base) and path.is_file() else None


async def picture_file(
    session: AsyncSession, site_id: uuid.UUID, sample_id: uuid.UUID, *, actor: str, actor_id: uuid.UUID
) -> Path:
    """The unblurred cut-out. Every view is audited (D48)."""
    row = await repository.sample(session, site_id, sample_id)
    path = None if row is None else file_of(row)
    if row is None or path is None:
        raise NotFoundError(NO_SAMPLE)
    await audit.record(
        session,
        action="training_sample.view",
        entity_type=SAMPLE,
        entity_id=str(row.id),
        actor_label=actor,
        actor_user_id=actor_id,
        site_id=site_id,
    )
    return path


def check_out(row: TrainingCheck) -> CheckOut:
    return CheckOut(
        id=row.id,
        status=row.status,  # type: ignore[arg-type]
        message=row.message,
        result=None if row.result is None else CheckResult.model_validate(row.result),
        created_at=row.created_at,
        finished_at=row.finished_at,
    )


def sample_box(row: TrainingSample) -> SampleBox:
    return SampleBox.model_validate(row.box)


async def keep_days(session: AsyncSession, site_id: uuid.UUID) -> int:
    return await _setting(session, site_id, KEEP_KEY)


def older_than(now: datetime, days: int) -> datetime:
    return now - timedelta(days=days)


async def items_exist(session: AsyncSession, site_id: uuid.UUID, item_ids: Sequence[uuid.UUID]) -> bool:
    return await ppe.items_exist(session, site_id, item_ids)


async def latest_check(session: AsyncSession, site_id: uuid.UUID) -> TrainingCheck | None:
    return await repository.latest_check(session, site_id)
