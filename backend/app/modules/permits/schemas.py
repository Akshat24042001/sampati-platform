"""Permit to work requests and replies (D43). Describe the work, never the workers."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Literal

from pydantic import AwareDatetime, BaseModel, Field, field_validator

from backend.app.modules.permits.models import MAX_NOTE, MAX_WORK

PermitStatus = Literal["open", "closed", "expired"]


def _clean(value: str) -> str:
    text = " ".join(value.split())
    if not text:
        raise ValueError("Describe the work, for example: welding on tank 2.")
    return text


class PermitIn(BaseModel):
    zone_key: uuid.UUID
    work: str = Field(min_length=1, max_length=MAX_WORK)
    valid_until: AwareDatetime

    _work = field_validator("work")(_clean)


class PermitClose(BaseModel):
    note: str | None = Field(default=None, max_length=MAX_NOTE)


class PermitOut(BaseModel):
    id: uuid.UUID
    zone_key: uuid.UUID
    zone_name: str | None
    work: str
    issued_by: str
    opened_at: datetime
    valid_until: datetime
    closed_at: datetime | None
    closed_by: str | None
    close_note: str | None
    status: PermitStatus
