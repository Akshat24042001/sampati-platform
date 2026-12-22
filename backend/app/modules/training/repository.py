from __future__ import annotations

import uuid
from collections.abc import Sequence
from datetime import datetime

from sqlalchemy import delete, distinct, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.modules.training.models import (
    TrainingCheck,
    TrainingCollection,
    TrainingLabel,
    TrainingSample,
)

Row = TrainingCollection | TrainingSample | TrainingLabel | TrainingCheck


async def add(session: AsyncSession, row: Row) -> None:
    session.add(row)
    await session.flush()


async def collections(session: AsyncSession, site_id: uuid.UUID) -> Sequence[TrainingCollection]:
    stmt = (
        select(TrainingCollection)
        .where(TrainingCollection.site_id == site_id)
        .order_by(TrainingCollection.created_at.desc())
    )
    return (await session.scalars(stmt)).all()


async def collection(
    session: AsyncSession, site_id: uuid.UUID, collection_id: uuid.UUID
) -> TrainingCollection | None:
    stmt = select(TrainingCollection).where(
        TrainingCollection.site_id == site_id, TrainingCollection.id == collection_id
    )
    return await session.scalar(stmt)


async def sample_counts(session: AsyncSession, site_id: uuid.UUID) -> dict[uuid.UUID, int]:
    stmt = (
        select(TrainingSample.collection_id, func.count())
        .where(TrainingSample.site_id == site_id)
        .group_by(TrainingSample.collection_id)
    )
    return {cid: int(n) for cid, n in (await session.execute(stmt)).all()}


async def marked_counts(session: AsyncSession, site_id: uuid.UUID) -> dict[uuid.UUID, int]:
    """Per collection: samples with at least one mark."""
    stmt = (
        select(TrainingSample.collection_id, func.count(distinct(TrainingSample.id)))
        .join(TrainingLabel, TrainingLabel.sample_id == TrainingSample.id)
        .where(TrainingSample.site_id == site_id)
        .group_by(TrainingSample.collection_id)
    )
    return {cid: int(n) for cid, n in (await session.execute(stmt)).all()}


async def samples(
    session: AsyncSession, site_id: uuid.UUID, collection_id: uuid.UUID | None, *, marked_only: bool = False
) -> Sequence[TrainingSample]:
    stmt = select(TrainingSample).where(TrainingSample.site_id == site_id)
    if collection_id is not None:
        stmt = stmt.where(TrainingSample.collection_id == collection_id)
    if marked_only:
        stmt = stmt.where(TrainingSample.id.in_(select(TrainingLabel.sample_id)))
    return (await session.scalars(stmt.order_by(TrainingSample.taken_at, TrainingSample.id))).all()


async def sample(session: AsyncSession, site_id: uuid.UUID, sample_id: uuid.UUID) -> TrainingSample | None:
    stmt = select(TrainingSample).where(TrainingSample.site_id == site_id, TrainingSample.id == sample_id)
    return await session.scalar(stmt)


async def labels_of(session: AsyncSession, sample_ids: Sequence[uuid.UUID]) -> Sequence[TrainingLabel]:
    if not sample_ids:
        return []
    stmt = select(TrainingLabel).where(TrainingLabel.sample_id.in_(sample_ids))
    return (await session.scalars(stmt)).all()


async def label(session: AsyncSession, sample_id: uuid.UUID, item_id: uuid.UUID) -> TrainingLabel | None:
    stmt = select(TrainingLabel).where(TrainingLabel.sample_id == sample_id, TrainingLabel.item_id == item_id)
    return await session.scalar(stmt)


async def samples_before(
    session: AsyncSession, site_id: uuid.UUID, before: datetime
) -> Sequence[TrainingSample]:
    stmt = select(TrainingSample).where(TrainingSample.site_id == site_id, TrainingSample.created_at < before)
    return (await session.scalars(stmt)).all()


async def delete_samples(session: AsyncSession, ids: Sequence[uuid.UUID]) -> None:
    if ids:
        await session.execute(delete(TrainingSample).where(TrainingSample.id.in_(ids)))


async def check(session: AsyncSession, site_id: uuid.UUID, check_id: uuid.UUID) -> TrainingCheck | None:
    stmt = select(TrainingCheck).where(TrainingCheck.site_id == site_id, TrainingCheck.id == check_id)
    return await session.scalar(stmt)


async def latest_check(session: AsyncSession, site_id: uuid.UUID) -> TrainingCheck | None:
    stmt = (
        select(TrainingCheck)
        .where(TrainingCheck.site_id == site_id)
        .order_by(TrainingCheck.created_at.desc())
        .limit(1)
    )
    return await session.scalar(stmt)
