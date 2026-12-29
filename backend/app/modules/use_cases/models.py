"""use_cases: the library Aivaura sells from (D73). Migration 0028."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import Boolean, DateTime, Float, Integer, LargeBinary, String, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from backend.app.core.database import Base


class UseCase(Base):
    """A ready rule without a zone. What it means (measure, compare, number) never changes once saved."""

    __tablename__ = "use_cases"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    name: Mapped[str] = mapped_column(String(100), unique=True)
    help: Mapped[str] = mapped_column(String(300), default="")
    measure: Mapped[str] = mapped_column(String(40))
    compare: Mapped[str] = mapped_column(String(5))
    value: Mapped[float] = mapped_column(Float)
    value_open: Mapped[bool] = mapped_column(Boolean)  # the client may type their own number
    for_seconds: Mapped[int] = mapped_column(Integer)
    severity: Mapped[str] = mapped_column(String(10))
    window: Mapped[dict[str, Any] | None] = mapped_column(JSONB(none_as_null=True), nullable=True)
    permit: Mapped[str] = mapped_column(String(10), default="any")
    packs: Mapped[list[str]] = mapped_column(JSONB)
    retired: Mapped[bool] = mapped_column(Boolean, default=False)
    price: Mapped[bytes | None] = mapped_column(LargeBinary, nullable=True)  # encrypted, Aivaura only
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )
