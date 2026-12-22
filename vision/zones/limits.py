"""Zone limits from rules, so the colour on Live matches what the rules call a problem (D35).

A zone has its own people needed (min) and allowed (max). A `people_in_zone` rule on the zone
tightens them: "more than 0" means nobody allowed (max 0, any entry shows red), "fewer than 1"
means somebody needed (min 1, nobody shows Empty). Conflicting limits keep the zone's own.
"""

from __future__ import annotations

import logging
import math
from collections.abc import Sequence

from contracts.rules import Compare, RuleDef
from contracts.vision import ZoneDef

log = logging.getLogger(__name__)

ZONE_MEASURE = "people_in_zone"


def _rule_limits(rule: RuleDef) -> tuple[int | None, int | None]:
    """(min, max) that a rule implies: the count is fine inside them, a problem outside."""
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


def apply_rule_limits(zones: Sequence[ZoneDef], rules: Sequence[RuleDef]) -> list[ZoneDef]:
    out: list[ZoneDef] = []
    for zone in zones:
        low, high = zone.min_people, zone.max_people
        for rule in rules:
            if rule.measure != ZONE_MEASURE or zone.zone_id not in rule.zone_ids:
                continue
            rmin, rmax = _rule_limits(rule)
            low = max(low, rmin) if rmin is not None else low
            high = rmax if high is None else (min(high, rmax) if rmax is not None else high)
        if high is not None and high < low:
            log.warning("zone %s: rules ask for conflicting limits, the zone's own are used", zone.zone_id)
            out.append(zone)
            continue
        out.append(zone.model_copy(update={"min_people": low, "max_people": high}))
    return out
