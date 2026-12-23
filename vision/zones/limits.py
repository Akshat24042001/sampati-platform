"""Zone limits from rules, so the colour on Live matches what the rules call a problem (D35, D51).

A zone is only an area (D51): it has no limits of its own. A `people_in_zone` rule on the zone sets
them: "more than 0" means nobody allowed (max 0, any entry shows red), "fewer than 1" means somebody
needed (min 1, nobody shows Empty). Conflicting rules leave the zone as it is.
"""

from __future__ import annotations

import logging
from collections.abc import Sequence

from contracts.rules import RuleDef, zone_limits
from contracts.vision import ZoneDef

log = logging.getLogger(__name__)


def apply_rule_limits(zones: Sequence[ZoneDef], rules: Sequence[RuleDef]) -> list[ZoneDef]:
    out: list[ZoneDef] = []
    for zone in zones:
        found = zone_limits(zone.zone_id, rules, zone.min_people, zone.max_people)
        if found is None:
            log.warning("zone %s: rules ask for conflicting limits, the zone's own are used", zone.zone_id)
            out.append(zone)
            continue
        out.append(zone.model_copy(update={"min_people": found[0], "max_people": found[1]}))
    return out
