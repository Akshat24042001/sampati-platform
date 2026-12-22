from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict

Mark = Literal["real", "false_alert", "unsure"]


class IncidentOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    site_id: uuid.UUID
    rule_key: uuid.UUID
    rule_version: int
    subject_id: uuid.UUID
    severity: str
    status: str
    opened_at: datetime
    condition_since: datetime
    measure: str
    compare: str
    threshold: float
    value: float
    model_name: str
    explanation: dict[str, Any]
    acknowledged_by: str | None
    acknowledged_at: datetime | None
    resolved_by: str | None
    resolved_at: datetime | None
    resolved_reason: str | None
    mark: str | None
    marked_by: str | None
    marked_at: datetime | None
    # Repeats inside the rule's quiet time or over its cap; Telegram was not sent again (D45).
    repeats: int = 0
    last_repeat_at: datetime | None = None


class MarkIn(BaseModel):
    mark: Mark
