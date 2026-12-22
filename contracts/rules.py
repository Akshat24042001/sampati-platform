"""Rule definitions and firing records (blueprint 4.3). Rules are saved as checked data, never code."""

from __future__ import annotations

import re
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


class RuleDef(_Frozen):
    rule_id: str = Field(min_length=1)
    version: int = Field(ge=1)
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
    cooldown_seconds: int = Field(ge=0)
    actions: list[RuleAction] = Field(default_factory=list)

    @model_validator(mode="after")
    def _permit_needs_zone(self) -> RuleDef:
        if self.permit != "any" and not self.zone_ids:
            raise ValueError("a rule that depends on a permit must name a zone")
        return self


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
