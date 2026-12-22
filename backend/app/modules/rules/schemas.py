"""Rule request and reply shapes (blueprint 4.3). A rule is checked data, never code."""

from __future__ import annotations

import uuid

from pydantic import BaseModel, Field

from contracts.rules import Compare, PermitNeed, RuleWindow, Severity

# Measures a rule can use today. Each one is a plugin in vision/measures.
MEASURES = ("people_in_zone", "people_still_in_zone", "people_missing_ppe", "camera_health")
ZONE_MEASURE = "people_in_zone"
STILL_MEASURE = "people_still_in_zone"  # people not moving in a zone (D34)
PPE_MEASURE = "people_missing_ppe"  # people without safety kit items, Preview (D34, D38)
ZONE_MEASURES = (ZONE_MEASURE, STILL_MEASURE, PPE_MEASURE)
MAX_ITEMS = 20
CAMERA_MEASURE = "camera_health"
MAX_VALUE = 200
MAX_SECONDS = 86_400
MAX_NAME = 200
DEFAULT_COOLDOWN_SECONDS = 600


class RuleIn(BaseModel):
    name: str = Field(min_length=1, max_length=MAX_NAME)
    measure: str
    zone_ids: list[uuid.UUID] = Field(default_factory=list)
    camera_ids: list[uuid.UUID] = Field(default_factory=list)
    # Safety kit item ids, only for people_missing_ppe (at least one there).
    items: list[uuid.UUID] = Field(default_factory=list, max_length=MAX_ITEMS)
    compare: Compare
    value: float = Field(ge=0, le=MAX_VALUE)
    for_seconds: int = Field(ge=0, le=MAX_SECONDS)
    severity: Severity
    cooldown_seconds: int = Field(default=DEFAULT_COOLDOWN_SECONDS, ge=0, le=MAX_SECONDS)
    # When the rule is on (D42); None means always. Times are in the site time zone.
    window: RuleWindow | None = None
    # Zone rules only (D43): any, only while no permit is open, or only while one is open.
    permit: PermitNeed = "any"


class RuleOut(BaseModel):
    rule_key: uuid.UUID
    name: str
    measure: str
    zone_ids: list[str]
    camera_ids: list[str] = Field(default_factory=list)
    items: list[str] = Field(default_factory=list)
    compare: str
    value: float
    for_seconds: int
    severity: str
    cooldown_seconds: int = 0
    window: RuleWindow | None = None
    permit: PermitNeed = "any"


class RulesOut(BaseModel):
    """The draft rules when a draft exists, else the published ones."""

    version: int | None
    is_draft: bool
    rules: list[RuleOut]
