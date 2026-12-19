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


class ZoneStateOut(BaseModel):
    zone_key: uuid.UUID
    name: str
    min_people: int
    max_people: int | None
    state: StateName
    # Null when the state is Unknown and nothing was ever recorded.
    since: datetime | None
    periods: list[StatePeriodOut]


class ZoneStatesOut(BaseModel):
    """`day_start` is where the shift strip begins; `now` is where it ends."""

    day_start: datetime
    now: datetime
    zones: list[ZoneStateOut]
