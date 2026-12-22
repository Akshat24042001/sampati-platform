"""Rule definitions and firing records (blueprint 4.3). Rules are saved as checked data, never code."""

from __future__ import annotations

from enum import StrEnum
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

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
    severity: Severity
    cooldown_seconds: int = Field(ge=0)
    actions: list[RuleAction] = Field(default_factory=list)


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
