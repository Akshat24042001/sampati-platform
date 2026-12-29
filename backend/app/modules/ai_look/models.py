"""ai_looks (D70): one row for each question to Claude about a blocked camera. Migration 0027."""

from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import DateTime, Integer, String
from sqlalchemy.orm import Mapped, mapped_column

from backend.app.core.database import Base


class AiLook(Base):
    __tablename__ = "ai_looks"

    incident_id: Mapped[uuid.UUID] = mapped_column(primary_key=True)  # one question for one alert
    site_id: Mapped[uuid.UUID] = mapped_column()
    asked_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    thing: Mapped[str | None] = mapped_column(String(20), nullable=True)  # None: no usable answer
    input_tokens: Mapped[int] = mapped_column(Integer, default=0)
    output_tokens: Mapped[int] = mapped_column(Integer, default=0)
    error: Mapped[str | None] = mapped_column(String(60), nullable=True)
