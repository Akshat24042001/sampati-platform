"""Kit items as vision sees them (rows of `ppe_items`, typed in by the admin) and the PPE settings."""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum


class BodyArea(StrEnum):
    HEAD = "head"
    TORSO = "torso"
    FEET = "feet"
    HANDS = "hands"
    ANY = "any"


# Where on the person box a matching item must sit, as (top, bottom) fractions of the box height.
AREA_BANDS: dict[BodyArea, tuple[float, float]] = {
    BodyArea.HEAD: (0.0, 0.35),
    BodyArea.TORSO: (0.20, 0.70),
    BodyArea.FEET: (0.75, 1.0),
    BodyArea.HANDS: (0.0, 1.0),
    BodyArea.ANY: (0.0, 1.0),
}


@dataclass(frozen=True)
class PpeItem:
    item_id: str
    name: str
    words: str
    area: BodyArea
    enabled: bool = True


# Product defaults, copied from docs/SETTINGS.md (the backend registry holds the same numbers).
DEFAULT_CHECK_SECONDS = 5.0  # ppe.check_seconds
DEFAULT_MIN_SCORE = 0.30  # ppe.min_score
DEFAULT_MAX_PEOPLE = 4  # ppe.max_people_per_check
# Without a GPU one check takes many seconds, so checks are spaced at least this far apart.
CPU_MIN_CHECK_SECONDS = 15.0


@dataclass(frozen=True)
class PpeSettings:
    check_seconds: float = DEFAULT_CHECK_SECONDS
    min_score: float = DEFAULT_MIN_SCORE
    max_people: int = DEFAULT_MAX_PEOPLE
