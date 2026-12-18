"""setting_values: one stored value per (site, key, level, target). Missing row means inherit."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import DateTime, ForeignKey, String, UniqueConstraint, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from backend.app.core.database import Base


class SettingValue(Base):
    __tablename__ = "setting_values"
    __table_args__ = (
        UniqueConstraint("site_id", "key", "level", "target_id", postgresql_nulls_not_distinct=True),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    site_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("sites.id"))
    key: Mapped[str] = mapped_column(String(100))
    level: Mapped[str] = mapped_column(String(10))
    # Camera, zone or rule id. Null at site level. No foreign key: it points at three tables.
    target_id: Mapped[uuid.UUID | None] = mapped_column(nullable=True)
    value: Mapped[Any] = mapped_column(JSONB)
    updated_by: Mapped[str] = mapped_column(String(200))
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )
