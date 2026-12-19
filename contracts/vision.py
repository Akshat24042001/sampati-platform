"""Shared vision types (blueprint 3.2, 3.3).

All positions are in normalised frame coordinates: 0.0 is the left or top edge, 1.0 the right or
bottom edge. Zones drawn this way stay correct when a camera switches between sub and main stream.
"""

from __future__ import annotations

from datetime import datetime
from enum import StrEnum
from typing import Annotated, Self

from pydantic import AfterValidator, BaseModel, ConfigDict, Field, model_validator

# vision saves a zone sample and the camera watermark at least this often (frame time). Readers treat a
# camera whose watermark is older than this plus its read timeout as not seen now (blueprint 1.2 rule 1).
VISION_HEARTBEAT_SECONDS = 10.0

Unit = Annotated[float, Field(ge=0.0, le=1.0)]


def _require_utc(value: datetime) -> datetime:
    if value.tzinfo is None or value.utcoffset() is None:
        raise ValueError("time must carry a time zone (store UTC)")
    return value


AwareTime = Annotated[datetime, AfterValidator(_require_utc)]


class _Frozen(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


class Point(_Frozen):
    x: Unit
    y: Unit


class Box(_Frozen):
    """Person box. The foot point is the bottom centre (blueprint 3.2)."""

    x1: Unit
    y1: Unit
    x2: Unit
    y2: Unit

    @model_validator(mode="after")
    def _ordered(self) -> Self:
        if self.x2 <= self.x1 or self.y2 <= self.y1:
            raise ValueError("box needs x2 > x1 and y2 > y1")
        return self

    @property
    def foot(self) -> Point:
        return Point(x=(self.x1 + self.x2) / 2, y=self.y2)


class FrameMeta(_Frozen):
    camera_id: str = Field(min_length=1)
    index: int = Field(ge=0)
    ts: AwareTime
    width: int = Field(gt=0)
    height: int = Field(gt=0)


class Detection(_Frozen):
    box: Box
    confidence: float = Field(ge=0.0, le=1.0)


class Track(_Frozen):
    track_id: int = Field(ge=0)
    box: Box
    confidence: float = Field(ge=0.0, le=1.0)


def _area(points: tuple[Point, ...]) -> float:
    total = 0.0
    for a, b in zip(points, points[1:] + points[:1], strict=True):
        total += a.x * b.y - b.x * a.y
    return abs(total) / 2


class ZoneDef(_Frozen):
    zone_id: str = Field(min_length=1)
    name: str = Field(min_length=1)
    polygon: tuple[Point, ...] = Field(min_length=3)
    camera_ids: tuple[str, ...] = Field(min_length=1)
    min_people: int = Field(ge=0)
    max_people: int | None = Field(default=None, ge=0)

    @model_validator(mode="after")
    def _valid(self) -> Self:
        if _area(self.polygon) <= 0.0:
            raise ValueError("zone shape has no area")
        if self.max_people is not None and self.max_people < self.min_people:
            raise ValueError("max_people must be at least min_people")
        return self


class HealthReason(StrEnum):
    NO_FRAMES = "no_frames"
    FROZEN = "frozen"
    DARK = "dark"
    BLURRED = "blurred"
    MOVED = "moved"


class CameraHealth(_Frozen):
    """Healthy, or Unknown with exactly one named reason (blueprint 1.2 rule 1)."""

    camera_id: str = Field(min_length=1)
    ts: AwareTime
    reason: HealthReason | None = None

    @property
    def healthy(self) -> bool:
        return self.reason is None


class ZoneState(StrEnum):
    COVERED = "covered"
    SHORT = "short"
    EMPTY = "empty"
    OVER_LIMIT = "over_limit"
    UNKNOWN = "unknown"
    OFF = "off"


class ZoneCount(_Frozen):
    """Smoothed count for one zone. Unknown has no number, so it can never read as 0."""

    zone_id: str = Field(min_length=1)
    ts: AwareTime
    count: int | None = Field(ge=0)
    state: ZoneState
    partly_seen: bool = False

    @model_validator(mode="after")
    def _unknown_has_no_count(self) -> Self:
        if (self.state == ZoneState.UNKNOWN) != (self.count is None):
            raise ValueError("count must be empty exactly when the state is unknown")
        if self.state == ZoneState.EMPTY and self.count != 0:
            raise ValueError("an empty zone must have a count of 0")
        return self
