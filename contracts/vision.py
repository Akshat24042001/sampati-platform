"""Shared vision types (blueprint 3.2, 3.3).

All positions are in normalised frame coordinates: 0.0 is the left or top edge, 1.0 the right or
bottom edge. Zones drawn this way stay correct when a camera switches between sub and main stream.
"""

from __future__ import annotations

from datetime import datetime
from enum import StrEnum
from typing import Annotated, Literal, Self

from pydantic import AfterValidator, BaseModel, ConfigDict, Field, model_validator

# vision saves a zone sample and the camera watermark at least this often (frame time). Readers treat a
# camera whose watermark is older than this plus its read timeout as not seen now (blueprint 1.2 rule 1).
VISION_HEARTBEAT_SECONDS = 10.0
DEFAULT_BODY_OVERLAP = 0.3  # zone.body_overlap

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


# COCO classes the person model already knows besides people. No forklift class exists in COCO.
ThingKind = Literal["vehicle", "animal"]


class Thing(_Frozen):
    """A vehicle or an animal. Kept apart from people so it is never counted or tracked as one."""

    box: Box
    confidence: float = Field(ge=0.0, le=1.0)
    kind: ThingKind
    label: str  # car, truck, dog, cow ...


class Track(_Frozen):
    track_id: int = Field(ge=0)
    box: Box
    confidence: float = Field(ge=0.0, le=1.0)


def _area(points: tuple[Point, ...]) -> float:
    total = 0.0
    for a, b in zip(points, points[1:] + points[:1], strict=True):
        total += a.x * b.y - b.x * a.y
    return abs(total) / 2


def _side(a: Point, b: Point, c: Point) -> float:
    return (b.x - a.x) * (c.y - a.y) - (b.y - a.y) * (c.x - a.x)


def _edges_cross(a: Point, b: Point, c: Point, d: Point) -> bool:
    return _side(a, b, c) * _side(a, b, d) < 0 and _side(c, d, a) * _side(c, d, b) < 0


def shape_problem(points: tuple[Point, ...] | list[Point]) -> str | None:
    """A plain reason when a zone shape cannot be used, else None."""
    pts = tuple(points)
    if len(pts) < 3:
        return "A zone needs at least 3 corners."
    edges = list(zip(pts, pts[1:] + pts[:1], strict=True))
    for i, (a, b) in enumerate(edges):
        for j in range(i + 2, len(edges)):
            if i == 0 and j == len(edges) - 1:
                continue
            if _edges_cross(a, b, *edges[j]):
                return "The lines of this shape cross each other. Move a corner so the lines do not cross."
    if _area(pts) <= 0.0:
        return "This shape has no area. Move the corners apart."
    return None


# A zone is only an area (D51); what should happen there lives in rules. The zone-level setting
# `zone.type` only says whether the area is watched (counted) or ignored (people there never counted).
ZoneKind = Literal["watch", "ignore"]
ZONE_KINDS: tuple[ZoneKind, ...] = ("watch", "ignore")
IGNORE_KIND: ZoneKind = "ignore"


def read_kind(stored: object) -> ZoneKind:
    """`ignore` stays ignore; anything else, including values saved before D51, is a watched area."""
    return IGNORE_KIND if stored == IGNORE_KIND else "watch"


class ZoneDef(_Frozen):
    zone_id: str = Field(min_length=1)
    name: str = Field(min_length=1)
    polygon: tuple[Point, ...] = Field(min_length=3)
    camera_ids: tuple[str, ...] = Field(min_length=1)
    min_people: int = Field(ge=0)
    max_people: int | None = Field(default=None, ge=0)
    count_by: Literal["feet", "body"] = "feet"
    body_overlap: float = Field(default=DEFAULT_BODY_OVERLAP, gt=0, le=1)
    kind: ZoneKind = "watch"

    @model_validator(mode="after")
    def _valid(self) -> Self:
        if (problem := shape_problem(self.polygon)) is not None:
            raise ValueError(problem)
        if self.max_people is not None and self.max_people < self.min_people:
            raise ValueError("max_people must be at least min_people")
        return self


class HealthReason(StrEnum):
    NO_FRAMES = "no_frames"
    FROZEN = "frozen"
    DARK = "dark"
    BLURRED = "blurred"
    MOVED = "moved"
    BLOCKED = "blocked"  # something in front of the camera; zones it does not cover still count (D70)
    SYSTEM_OFF = "system_off"  # Sampati was off and no saved video was checked (D53)


class CameraHealth(_Frozen):
    """Healthy, or Unknown with exactly one named reason (blueprint 1.2 rule 1)."""

    camera_id: str = Field(min_length=1)
    ts: AwareTime
    reason: HealthReason | None = None
    covered_percent: int = Field(default=0, ge=0, le=100)  # with BLOCKED: how much of the view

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
