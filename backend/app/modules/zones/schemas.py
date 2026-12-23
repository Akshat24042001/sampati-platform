"""Zone request and reply shapes. Corners are fractions of the picture, 0 to 1 (D18)."""

from __future__ import annotations

import uuid
from typing import Self

from pydantic import BaseModel, Field

from backend.app.modules.zones.models import Zone
from contracts.vision import Point


class ZoneIn(BaseModel):
    camera_id: uuid.UUID
    name: str = Field(min_length=1, max_length=200)
    polygon: list[Point]
    # A zone is only an area (D51). Ignored areas are never counted (D47); limits come from rules.
    ignored: bool = False


class ZonePatch(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=200)
    polygon: list[Point] | None = None
    ignored: bool | None = None


class ZoneOut(BaseModel):
    id: uuid.UUID
    name: str
    polygon: list[Point]
    # People here are never counted. Pickers and reports leave ignored areas out.
    ignored: bool

    @classmethod
    def of(cls, zone: Zone, ignored: bool) -> Self:
        return cls(
            id=zone.zone_key, name=zone.name, polygon=[Point(**p) for p in zone.polygon], ignored=ignored
        )


class ZonesOut(BaseModel):
    """The draft zones of a camera when a draft exists, else the published ones."""

    version: int | None
    is_draft: bool
    zones: list[ZoneOut]


class FeetOut(BaseModel):
    points: list[Point]
