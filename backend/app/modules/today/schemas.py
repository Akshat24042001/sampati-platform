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
    # True while the state is Unknown only because the camera is in a short drop (D67).
    reconnecting: bool = False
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


CameraStatusName = Literal["healthy", "weak", "reconnecting", "cannot_see", "starting", "off"]


class CameraStatusOut(BaseModel):
    """One camera, in words that hold still (D67). `reason` and `since` are set while it is not seen."""

    camera_id: uuid.UUID
    name: str
    status: CameraStatusName
    reason: str | None = None
    since: datetime | None = None
    drops: int = 0


class CamerasStatusOut(BaseModel):
    cameras: list[CameraStatusOut]
    # Every camera drops together: one network problem, not one problem per camera.
    network_problem: bool
    # `drops` counts over this many minutes.
    window_minutes: int


RuleStateName = Literal[
    "off", "outside_hours", "permit_open", "no_permit", "alerting", "cannot_see", "watching"
]


class RuleStateOut(BaseModel):
    rule_key: uuid.UUID
    state: RuleStateName
