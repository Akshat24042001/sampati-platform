"""Zone sample, zone state, camera health and watermark tables. Written by `vision`, read here (D26)."""

from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy.orm import Mapped

from backend.app.core.database import Base
from contracts.db.tables import (
    camera_health_periods,
    catchup_jobs,
    vision_status,
    vision_watermarks,
    zone_samples,
    zone_state_periods,
)


class ZoneSample(Base):
    __table__ = zone_samples

    site_id: Mapped[uuid.UUID]
    zone_key: Mapped[uuid.UUID]
    ts: Mapped[datetime]
    count: Mapped[int | None]
    state: Mapped[str]


class ZoneStatePeriod(Base):
    __table__ = zone_state_periods

    site_id: Mapped[uuid.UUID]
    zone_key: Mapped[uuid.UUID]
    state: Mapped[str]
    started_at: Mapped[datetime]
    ended_at: Mapped[datetime | None]


class CameraHealthPeriod(Base):
    __table__ = camera_health_periods

    site_id: Mapped[uuid.UUID]
    camera_id: Mapped[uuid.UUID]
    healthy: Mapped[bool]
    reason: Mapped[str | None]
    started_at: Mapped[datetime]
    ended_at: Mapped[datetime | None]


class VisionWatermark(Base):
    __table__ = vision_watermarks

    site_id: Mapped[uuid.UUID]
    camera_id: Mapped[uuid.UUID]
    last_ts: Mapped[datetime]


class VisionStatus(Base):
    __table__ = vision_status

    site_id: Mapped[uuid.UUID]
    loaded_version: Mapped[int]
    updated_at: Mapped[datetime]


class CatchupJob(Base):
    """One camera and one stretch of time Sampati was off (D53). Only `told_at` is written here."""

    __table__ = catchup_jobs

    id: Mapped[uuid.UUID]
    site_id: Mapped[uuid.UUID]
    camera_id: Mapped[uuid.UUID]
    gap_start: Mapped[datetime]
    gap_end: Mapped[datetime]
    done_to: Mapped[datetime]
    status: Mapped[str]
    no_video_seconds: Mapped[int]
    found: Mapped[int]
    finished_at: Mapped[datetime | None]
    told_at: Mapped[datetime | None]
