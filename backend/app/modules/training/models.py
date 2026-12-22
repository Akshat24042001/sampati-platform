"""Training pictures (D48). Migration 0017.

A collection is a camera and a time window (or a bin for uploaded pictures). Vision saves person
cut-outs as samples while the window is open; the Owner marks each one per safety kit item.
"""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import DateTime, ForeignKey, Integer, String, Text, UniqueConstraint, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from backend.app.core.database import Base

MAX_NAME = 100
MAX_USER = 200


class TrainingCollection(Base):
    __tablename__ = "training_collections"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    site_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("sites.id"))
    name: Mapped[str] = mapped_column(String(MAX_NAME))
    # None: a collection of uploaded pictures only, with no window.
    camera_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("cameras.id"), nullable=True)
    starts_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    ends_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    every_seconds: Mapped[int] = mapped_column(Integer)
    max_pictures: Mapped[int] = mapped_column(Integer)
    created_by: Mapped[str] = mapped_column(String(MAX_USER))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class TrainingSample(Base):
    __tablename__ = "training_samples"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    site_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("sites.id"))
    collection_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("training_collections.id", ondelete="CASCADE")
    )
    camera_id: Mapped[uuid.UUID | None] = mapped_column(nullable=True)
    taken_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    # Relative to the training folder: "<collection id>/<sample id>.jpg". Never a camera address.
    path: Mapped[str] = mapped_column(String(200))
    box: Mapped[dict[str, Any]] = mapped_column(JSONB)
    zone_key: Mapped[uuid.UUID | None] = mapped_column(nullable=True)
    source: Mapped[str] = mapped_column(String(10))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class TrainingLabel(Base):
    __tablename__ = "training_labels"
    __table_args__ = (UniqueConstraint("sample_id", "item_id"),)

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    sample_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("training_samples.id", ondelete="CASCADE"))
    item_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("ppe_items.id", ondelete="CASCADE"))
    value: Mapped[str] = mapped_column(String(10))
    marked_by: Mapped[str] = mapped_column(String(MAX_USER))
    marked_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class TrainingCheck(Base):
    """One "Check how good the safety kit check is" request. Vision fills status and result."""

    __tablename__ = "training_checks"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    site_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("sites.id"))
    status: Mapped[str] = mapped_column(String(10))
    message: Mapped[str | None] = mapped_column(Text, nullable=True)
    result: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)
    created_by: Mapped[str] = mapped_column(String(MAX_USER))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
