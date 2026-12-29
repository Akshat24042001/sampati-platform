from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict


@dataclass(frozen=True)
class AuditFilter:
    """What to show. Every field is optional; `date_to` is not included."""

    action: str | None = None
    entity_type: str | None = None
    actor_user_id: uuid.UUID | None = None
    date_from: datetime | None = None
    date_to: datetime | None = None
    # Set for a client's own people: Aivaura's changes to the plan and technical settings are left out.
    client_settings: frozenset[str] | None = None
    provider_only: bool = False


class AuditEntryOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    created_at: datetime
    site_id: uuid.UUID | None
    actor_user_id: uuid.UUID | None
    actor_label: str
    action: str
    entity_type: str
    entity_id: str | None
    old_value: dict[str, Any] | None
    new_value: dict[str, Any] | None
    source_ip: str | None
    reason: str | None
