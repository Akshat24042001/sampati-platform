"""Rule request and reply shapes (blueprint 4.3). A rule is checked data, never code."""

from __future__ import annotations

import uuid

from pydantic import BaseModel, Field

from contracts.rules import THING_MEASURES, Compare, PermitNeed, RuleStill, RuleWindow, Severity

# Measures a rule can use today. Each one is a plugin in vision/measures.
MEASURES = ("people_in_zone", "people_still_in_zone", "people_missing_ppe", "camera_health", *THING_MEASURES)
ZONE_MEASURE = "people_in_zone"
STILL_MEASURE = "people_still_in_zone"  # people not moving in a zone (D34)
PPE_MEASURE = "people_missing_ppe"  # people without safety kit items, Preview (D34, D38)
ZONE_MEASURES = (ZONE_MEASURE, STILL_MEASURE, PPE_MEASURE, *THING_MEASURES)
MAX_ITEMS = 20
CAMERA_MEASURE = "camera_health"
MAX_VALUE = 200
MAX_SECONDS = 86_400
MAX_NAME = 200
MAX_PER_HOUR = 3600  # one a second; a cap only needs to stop a flood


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
    # Alert limits (D45), all optional. None means the site setting, or no cap for max_per_hour.
    cooldown_seconds: int | None = Field(default=None, ge=0, le=MAX_SECONDS)
    clear_after_seconds: int | None = Field(default=None, ge=0, le=MAX_SECONDS)
    max_per_hour: int | None = Field(default=None, ge=1, le=MAX_PER_HOUR)
    # people_still_in_zone only (D46). None means the camera's "not moving" settings.
    still: RuleStill | None = None
    # When the rule is on (D42); None means always. Times are in the site time zone.
    window: RuleWindow | None = None
    # Zone rules only (D43): any, only while no permit is open, or only while one is open.
    permit: PermitNeed = "any"
    # None keeps what the rule has (a new rule is on), so editing a switched-off rule leaves it off.
    enabled: bool | None = None
    # The sold use case it is made from (D73). A client's new rule needs one, once their site has a list.
    use_case_id: uuid.UUID | None = None


class RuleSwitch(BaseModel):
    enabled: bool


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
    cooldown_seconds: int | None = None
    clear_after_seconds: int | None = None
    max_per_hour: int | None = None
    still: RuleStill | None = None
    window: RuleWindow | None = None
    permit: PermitNeed = "any"
    enabled: bool = True
    use_case_id: uuid.UUID | None = None
    given: bool = True  # False: its use case was taken away, so it does not run. Only Aivaura sees these


class RulesOut(BaseModel):
    """The draft rules when a draft exists, else the published ones."""

    version: int | None
    is_draft: bool
    rules: list[RuleOut]
