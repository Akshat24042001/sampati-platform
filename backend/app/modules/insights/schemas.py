from __future__ import annotations

import uuid
from datetime import date
from typing import Literal

from pydantic import BaseModel

AlertKind = Literal[
    "someone_entered",
    "nobody_there",
    "too_many",
    "too_few",
    "exact_count",
    "not_moving",
    "safety_kit",
    "camera",
    "vehicle",
    "animal",
    "near_vehicle",
    "other",
]
ReportState = Literal["covered", "short", "empty", "over_limit", "unknown", "off"]


class TotalsOut(BaseModel):
    alerts: int
    high: int
    medium: int
    low: int
    # Shares are 0 to 1. Null when there is nothing to divide by.
    acknowledged_share: float | None
    median_minutes_to_acknowledge: float | None
    # Share of marked alerts marked "false alert". Null when no alert was marked.
    false_alarm_share: float | None


class DayOut(BaseModel):
    day: date
    high: int
    medium: int
    low: int


class KindOut(BaseModel):
    kind: AlertKind
    alerts: int


class ZoneAlertsOut(BaseModel):
    # The zone (or camera) the alert was about. Name is null when it is no longer known.
    zone_key: uuid.UUID
    name: str | None
    alerts: int


class BusyZoneOut(BaseModel):
    zone_key: uuid.UUID
    name: str
    # 24 values, local hours 0 to 23: average people seen. Null when the camera could not see.
    hours: list[float | None]
    # Share of samples where the camera could see (0 to 1). Null when there were no samples.
    known_share: float | None


class StateSecondsOut(BaseModel):
    state: ReportState
    seconds: float


class ZoneStateTimeOut(BaseModel):
    zone_key: uuid.UUID
    name: str
    # Time with no record counts as unknown, never empty.
    states: list[StateSecondsOut]


class CameraUptimeOut(BaseModel):
    camera_id: uuid.UUID
    name: str | None
    healthy_share: float


class InsightsOut(BaseModel):
    """Local days `from_day` to `to_day` (both included) in the site time zone."""

    from_day: date
    to_day: date
    timezone: str
    totals: TotalsOut
    previous: TotalsOut
    per_day: list[DayOut]
    by_type: list[KindOut]
    by_zone: list[ZoneAlertsOut]
    busy_hours: list[BusyZoneOut]
    state_time: list[ZoneStateTimeOut]
    camera_uptime: list[CameraUptimeOut]
