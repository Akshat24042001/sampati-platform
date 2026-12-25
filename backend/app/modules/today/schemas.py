from __future__ import annotations

import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel

StateName = Literal["covered", "short", "empty", "over_limit", "unknown", "off"]


class StatePeriodOut(BaseModel):
    state: StateName
    started_at: datetime
    # Null while the period is still open.
    ended_at: datetime | None


class PointOut(BaseModel):
    x: float
    y: float


class ZoneStateOut(BaseModel):
    zone_key: uuid.UUID
    name: str
    # Limits from the zone's people rules (D51). 0 and null mean no limits: just a count.
    min_people: int
    max_people: int | None
    # Corners as fractions of the picture (0 to 1), and the camera that watches the zone (null if none).
    polygon: list[PointOut]
    camera_id: uuid.UUID | None
    state: StateName
    # People in the zone, smoothed, as vision last saved it. Null when the state is Unknown (never 0).
    count: int | None = None
    # Null when the state is Unknown and nothing was ever recorded.
    since: datetime | None
    periods: list[StatePeriodOut]


class ZoneStatesOut(BaseModel):
    """`day_start` is where the shift strip begins; `now` is where it ends."""

    day_start: datetime
    now: datetime
    zones: list[ZoneStateOut]


RuleStateName = Literal[
    "off", "outside_hours", "permit_open", "no_permit", "alerting", "cannot_see", "watching"
]


class RuleStateOut(BaseModel):
    rule_key: uuid.UUID
    state: RuleStateName
