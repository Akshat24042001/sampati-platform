"""The incidents tables. Defined once in `contracts.db.tables` (D26) because `vision` writes them."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from sqlalchemy.orm import Mapped

from backend.app.core.database import Base
from contracts.db.tables import incident_media, incidents


class Incident(Base):
    __table__ = incidents

    id: Mapped[uuid.UUID]
    site_id: Mapped[uuid.UUID]
    rule_key: Mapped[uuid.UUID]
    rule_version: Mapped[int]
    subject_id: Mapped[uuid.UUID]
    severity: Mapped[str]
    status: Mapped[str]
    opened_at: Mapped[datetime]
    condition_since: Mapped[datetime]
    measure: Mapped[str]
    compare: Mapped[str]
    threshold: Mapped[float]
    value: Mapped[float]
    model_name: Mapped[str]
    explanation: Mapped[dict[str, Any]]
    idempotency_key: Mapped[str]
    acknowledged_by: Mapped[str | None]
    acknowledged_at: Mapped[datetime | None]
    resolved_by: Mapped[str | None]
    resolved_at: Mapped[datetime | None]
    resolved_reason: Mapped[str | None]
    mark: Mapped[str | None]
    marked_by: Mapped[str | None]
    marked_at: Mapped[datetime | None]
    repeats: Mapped[int]
    last_repeat_at: Mapped[datetime | None]
    condition_ended_at: Mapped[datetime | None]
    condition_end_reason: Mapped[str | None]
    found_late: Mapped[bool]


class IncidentMedia(Base):
    __table__ = incident_media

    id: Mapped[uuid.UUID]
    incident_id: Mapped[uuid.UUID]
    kind: Mapped[str]
    path: Mapped[str]
    created_at: Mapped[datetime]
    position: Mapped[int | None]
    taken_at: Mapped[datetime | None]
