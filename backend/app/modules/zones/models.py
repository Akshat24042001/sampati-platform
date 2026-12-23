"""zones and zone_cameras. Zones belong to one config version; published ones are read-only."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import DateTime, ForeignKey, Integer, String, UniqueConstraint, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from backend.app.core.database import Base
from contracts.db.tables import foot_points


class Zone(Base):
    __tablename__ = "zones"
    __table_args__ = (UniqueConstraint("config_version_id", "zone_key"),)

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    site_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("sites.id"))
    config_version_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("config_versions.id"))
    # Stays the same from one version to the next. Settings and rules point at it.
    zone_key: Mapped[uuid.UUID] = mapped_column()
    name: Mapped[str] = mapped_column(String(200))
    # Corners as fractions of the picture, 0 to 1: [{"x": 0.1, "y": 0.2}, ...]
    polygon: Mapped[list[dict[str, Any]]] = mapped_column(JSONB)
    min_people: Mapped[int] = mapped_column(Integer)
    max_people: Mapped[int | None] = mapped_column(Integer, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    # `watch` or `ignore` as this version was saved (D47, D51), so Undo can put `zone.type` back.
    purpose: Mapped[str | None] = mapped_column(String(20), nullable=True)


class ZoneCamera(Base):
    __tablename__ = "zone_cameras"

    zone_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("zones.id"), primary_key=True)
    camera_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("cameras.id"), primary_key=True)


class FootPoint(Base):
    """A recent foot position. Written by vision. Positions only, no person or track (blueprint 1.3)."""

    __table__ = foot_points

    site_id: Mapped[uuid.UUID]
    camera_id: Mapped[uuid.UUID]
    slot: Mapped[int]
    x: Mapped[float]
    y: Mapped[float]
    ts: Mapped[datetime]
