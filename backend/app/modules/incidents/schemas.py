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
    # When the condition stopped (A-10). Null while it goes on, and on alerts from before A-10.
    condition_ended_at: datetime | None = None
    # `cleared`, or `unknown` when the camera could not see from that time on.
    condition_end_reason: Literal["cleared", "unknown"] | None = None
    # Found later in saved video, after Sampati was off (D53). The times are when it really happened.
    found_late: bool = False
    # The camera's name for a camera alert. Zone alerts leave it empty; screens know the zones.
    subject_name: str | None = None


class StripPictureOut(BaseModel):
    """One picture of the alert's strip (A-11): its order and the frame time it shows."""

    model_config = ConfigDict(from_attributes=True)

    position: int
    taken_at: datetime


class MarkIn(BaseModel):
    mark: Mark
