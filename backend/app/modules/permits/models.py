"""Permits to work on a zone (D43). Migration 0015.

A permit is open while `closed_at` is empty and now is before `valid_until`, so expiry needs no job.
"""

from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, Index, String, func
from sqlalchemy.orm import Mapped, mapped_column

from backend.app.core.database import Base

MAX_WORK = 200
MAX_NOTE = 300
MAX_USER = 200


class Permit(Base):
    __tablename__ = "permits"
    __table_args__ = (Index("ix_permits_site_zone", "site_id", "zone_key"),)

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    site_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("sites.id"))
    # The zone key rules and vision use (zones.zone_key), so a permit outlives zone versions.
    zone_key: Mapped[uuid.UUID] = mapped_column()
    work: Mapped[str] = mapped_column(String(MAX_WORK))
    issued_by: Mapped[str] = mapped_column(String(MAX_USER))
    opened_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    valid_until: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    closed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    closed_by: Mapped[str | None] = mapped_column(String(MAX_USER), nullable=True)
    close_note: Mapped[str | None] = mapped_column(String(MAX_NOTE), nullable=True)
