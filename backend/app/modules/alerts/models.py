"""alert_jobs: one row per message to send, so nothing goes out twice (D39). Migration 0014.

`channel` is `telegram`, or `whatsapp:` and a short mark of the phone number (D63).
"""

from __future__ import annotations

import uuid
from datetime import date, datetime

from sqlalchemy import CheckConstraint, Date, DateTime, Integer, String, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column

from backend.app.core.database import Base

KINDS = ("opened", "closed")
# held: over the hourly cap, not sent; summarized: named in a held-back summary (D45).
STATUSES = ("pending", "sent", "failed", "held", "summarized")


class AlertJob(Base):
    __tablename__ = "alert_jobs"
    __table_args__ = (
        UniqueConstraint("incident_id", "channel", "kind", name="uq_alert_jobs_once"),
        CheckConstraint("kind IN ('opened', 'closed')", name="ck_alert_jobs_kind"),
        CheckConstraint(
            "status IN ('pending', 'sent', 'failed', 'held', 'summarized')", name="ck_alert_jobs_status"
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    incident_id: Mapped[uuid.UUID] = (
        mapped_column()
    )  # FK in migration 0014; `incidents` is in the contracts metadata
    channel: Mapped[str] = mapped_column(String(20))
    kind: Mapped[str] = mapped_column(String(10))
    status: Mapped[str] = mapped_column(String(10), default="pending")
    attempts: Mapped[int] = mapped_column(Integer, default=0)
    next_try_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    last_error: Mapped[str | None] = mapped_column(String(300), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    sent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class AlertNotice(Base):
    """A message about the connection that went out, at most once a day per camera (D67). Migration 0025."""

    __tablename__ = "alert_notices"
    __table_args__ = (UniqueConstraint("site_id", "kind", "subject_id", "day", name="uq_alert_notices_once"),)

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    site_id: Mapped[uuid.UUID] = mapped_column()
    kind: Mapped[str] = mapped_column(String(20))
    subject_id: Mapped[uuid.UUID] = mapped_column()
    day: Mapped[date] = mapped_column(Date)
    sent_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
