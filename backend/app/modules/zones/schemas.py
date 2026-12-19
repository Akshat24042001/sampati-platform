"""Zone request and reply shapes. Corners are fractions of the picture, 0 to 1 (D18)."""

from __future__ import annotations

import uuid
from typing import Self

from pydantic import BaseModel, Field

from backend.app.modules.zones.models import Zone
from contracts.vision import Point

MAX_PEOPLE = 200


class ZoneIn(BaseModel):
    camera_id: uuid.UUID
    name: str = Field(min_length=1, max_length=200)
    polygon: list[Point]
    min_people: int = Field(default=1, ge=0, le=MAX_PEOPLE)
    max_people: int | None = Field(default=None, ge=0, le=MAX_PEOPLE)


class ZonePatch(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=200)
    polygon: list[Point] | None = None
    min_people: int | None = Field(default=None, ge=0, le=MAX_PEOPLE)
    # `null` means no limit, so the service tells "not sent" from "sent as null" by `model_fields_set`.
    max_people: int | None = Field(default=None, ge=0, le=MAX_PEOPLE)


class ZoneOut(BaseModel):
    id: uuid.UUID
    name: str
    polygon: list[Point]
    min_people: int
    max_people: int | None

    @classmethod
    def of(cls, zone: Zone) -> Self:
        return cls(
            id=zone.zone_key,
            name=zone.name,
            polygon=[Point(**p) for p in zone.polygon],
            min_people=zone.min_people,
            max_people=zone.max_people,
        )


class ZonesOut(BaseModel):
    """The draft zones of a camera when a draft exists, else the published ones."""

    version: int | None
    is_draft: bool
    zones: list[ZoneOut]


class FeetOut(BaseModel):
    points: list[Point]
