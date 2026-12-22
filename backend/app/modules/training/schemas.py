"""Training pictures requests and replies (D48). Owner only. Nothing names a person."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Literal

from pydantic import AwareDatetime, BaseModel, Field

from backend.app.modules.training.models import MAX_NAME
from contracts.training import CheckResult, CheckStatus, LabelValue, SampleSource

# Field limits. The setting `training.max_pictures` caps max_pictures further.
MIN_EVERY_SECONDS = 2
MAX_EVERY_SECONDS = 3600
MIN_PICTURES = 1

CollectionStatus = Literal["waiting", "collecting", "finished", "uploads"]


class CollectionIn(BaseModel):
    """A camera and a window; leave the camera out for a collection of uploaded pictures only."""

    name: str | None = Field(default=None, max_length=MAX_NAME)
    camera_id: uuid.UUID | None = None
    starts_at: AwareDatetime | None = None  # None: now
    ends_at: AwareDatetime | None = None  # needed with a camera
    every_seconds: int | None = Field(default=None, ge=MIN_EVERY_SECONDS, le=MAX_EVERY_SECONDS)
    max_pictures: int | None = Field(default=None, ge=MIN_PICTURES)


class CollectionOut(BaseModel):
    id: uuid.UUID
    name: str
    camera_id: uuid.UUID | None
    camera_name: str | None
    starts_at: datetime | None
    ends_at: datetime | None
    every_seconds: int
    max_pictures: int
    pictures: int
    marked: int
    status: CollectionStatus
    created_by: str
    created_at: datetime


class SampleOut(BaseModel):
    id: uuid.UUID
    collection_id: uuid.UUID
    taken_at: datetime
    source: SampleSource
    zone_key: uuid.UUID | None
    # item id -> mark, only the items marked so far
    labels: dict[str, LabelValue]


class LabelIn(BaseModel):
    item_id: uuid.UUID
    value: LabelValue | None  # None takes the mark away


class CheckOut(BaseModel):
    id: uuid.UUID
    status: CheckStatus
    message: str | None
    result: CheckResult | None
    created_at: datetime
    finished_at: datetime | None


class AppliedOut(BaseModel):
    level: float
