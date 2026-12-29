"""Rule definitions and firing records (blueprint 4.3). Rules are saved as checked data, never code."""

from __future__ import annotations

import math
import re
from collections.abc import Sequence
from datetime import datetime
from enum import StrEnum
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from contracts.vision import AwareTime


class _Frozen(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid", populate_by_name=True)


class Compare(StrEnum):
    LT = "lt"
    LTE = "lte"
    GT = "gt"
    GTE = "gte"
    EQ = "eq"


class Severity(StrEnum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"


class RuleAction(_Frozen):
    after_seconds: int = Field(ge=0)
    to: str = Field(min_length=1)
    by: list[str] = Field(min_length=1)
    if_: Literal["not_acknowledged"] | None = Field(default=None, alias="if")


DAYS_IN_WEEK = 7
_CLOCK = re.compile(r"^([01]\d|2[0-3]):[0-5]\d$")
PermitNeed = Literal["any", "without", "with"]


class RuleWindow(_Frozen):
    """When a rule is on (D42). Days 0 = Monday to 6 = Sunday, times "HH:MM" in the site time zone.

    An end at or before the start crosses midnight and belongs to the start day.
    """

    days: tuple[int, ...] = Field(min_length=1, max_length=DAYS_IN_WEEK)
    start: str
    end: str

    @field_validator("days")
    @classmethod
    def _days(cls, value: tuple[int, ...]) -> tuple[int, ...]:
        if len(set(value)) != len(value) or any(d < 0 or d >= DAYS_IN_WEEK for d in value):
            raise ValueError("days must be different numbers from 0 (Monday) to 6 (Sunday)")
        return tuple(sorted(value))

    @field_validator("start", "end")
    @classmethod
    def _clock(cls, value: str) -> str:
        if not _CLOCK.match(value):
            raise ValueError("a time must look like 07:30 (24 hour clock)")
        return value


class RuleStill(_Frozen):
    """How still a person must be to count as "not moving" for one rule (D46).

    Same meaning as the settings `still.window_seconds` and `still.move_limit` (D37).
    """

    window_seconds: float = Field(gt=0)
    move_limit: float = Field(gt=0, le=1)


class RuleDef(_Frozen):
    rule_id: str = Field(min_length=1)
    version: int = Field(ge=1)
    # False: the owner switched the rule off. It alerts nobody and gives its zone no limits.
    enabled: bool = True
    name: str = Field(min_length=1)
    measure: str = Field(min_length=1)
    zone_ids: tuple[str, ...] = ()
    camera_ids: tuple[str, ...] = ()
    # Safety kit item ids for `people_missing_ppe` (D38); empty means every enabled item.
    items: tuple[str, ...] = ()
    compare: Compare
    value: float = Field(ge=0)
    for_seconds: int = Field(ge=0)
    schedule: str = "always"
    # None means always (D42). `permit` gates zone rules on an open permit to work (D43).
    window: RuleWindow | None = None
    permit: PermitNeed = "any"
    severity: Severity
    # Alert limits (D45). None means the site setting (`rules.cooldown_minutes`,
    # `rules.clear_after_seconds`) or, for `max_per_hour`, no cap. Vision fills the setting in.
    cooldown_seconds: int | None = Field(default=None, ge=0)
    clear_after_seconds: int | None = Field(default=None, ge=0)
    max_per_hour: int | None = Field(default=None, ge=1)
    # `people_still_in_zone` only (D46); None means the camera's own "not moving" settings.
    still: RuleStill | None = None
    # The sold use case this rule was made from (D73). None: made freely, or before use cases.
    use_case_id: str | None = None
    actions: list[RuleAction] = Field(default_factory=list)

    @model_validator(mode="after")
    def _permit_needs_zone(self) -> RuleDef:
        if self.permit != "any" and not self.zone_ids:
            raise ValueError("a rule that depends on a permit must name a zone")
        return self


ZONE_MEASURE = "people_in_zone"
# Vehicles and animals in a zone, and people on foot where a vehicle is.
THING_MEASURES = ("vehicles_in_zone", "animals_in_zone", "people_near_vehicle")


def rule_limits(rule: RuleDef) -> tuple[int | None, int | None]:
    """(min, max) that a people rule implies: the count is fine inside them, a problem outside."""
    v = rule.value
    if rule.compare == Compare.GT:
        return None, math.floor(v)
    if rule.compare == Compare.GTE:
        top = math.ceil(v) - 1
        return None, top if top >= 0 else None
    if rule.compare == Compare.LT:
        return math.ceil(v), None
    if rule.compare == Compare.LTE:
        return math.floor(v) + 1, None
    return None, None


def zone_limits(
    zone_id: str, rules: Sequence[RuleDef], low: int = 0, high: int | None = None
) -> tuple[int, int | None] | None:
    """Limits of a zone after its people rules tighten them (D35, D51), or None when they conflict.

    A zone is only an area (D51), so with no rule it has no limits: needed 0, allowed any number.
    """
    for rule in rules:
        if not rule.enabled or rule.measure != ZONE_MEASURE or zone_id not in rule.zone_ids:
            continue
        rmin, rmax = rule_limits(rule)
        low = max(low, rmin) if rmin is not None else low
        high = rmax if high is None else (min(high, rmax) if rmax is not None else high)
    if high is not None and high < low:
        return None
    return low, high


class Firing(_Frozen):
    """Why a rule fired: everything needed to explain it (blueprint 1.2)."""

    rule_id: str
    rule_version: int
    subject_id: str
    measure: str
    value: float
    compare: Compare
    threshold: float
    condition_since: AwareTime
    fired_at: AwareTime
    severity: Severity
    # True when this episode came inside the quiet time or over the hourly cap: it is counted on the
    # last incident of the rule and subject, no new incident and no new message (D45).
    repeat: bool = False


MINUTES_PER_HOUR = 60


def _minutes(clock: str) -> int:
    hours, minutes = clock.split(":")
    return int(hours) * MINUTES_PER_HOUR + int(minutes)


def in_window(window: RuleWindow | None, local_dt: datetime) -> bool:
    """True when `local_dt` (already in the site time zone) is inside the window. None is always.

    An end at or before the start crosses midnight: the part after midnight belongs to the day
    before, so a Monday 22:00 to 06:00 window is on until Tuesday 06:00.
    """
    if window is None:
        return True
    day = local_dt.weekday()
    now = local_dt.hour * MINUTES_PER_HOUR + local_dt.minute
    start, end = _minutes(window.start), _minutes(window.end)
    if start < end:
        return day in window.days and start <= now < end
    yesterday = (day - 1) % DAYS_IN_WEEK
    return (day in window.days and now >= start) or (yesterday in window.days and now < end)
