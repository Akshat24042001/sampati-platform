"""people_still_in_zone: people in a zone who have barely moved for a while (D34, D37).

Unknown when the zone is Unknown or the still count is not known yet (camera warming up or unable
to see). Never 0 by default.
"""

from __future__ import annotations

from contracts.rules import RuleDef
from contracts.vision import ZoneState
from vision.measures.base import MeasureInput, register


class PeopleStillInZone:
    name = "people_still_in_zone"

    def subjects(self, rule: RuleDef) -> tuple[str, ...]:
        return rule.zone_ids

    def value(self, rule: RuleDef, subject_id: str, inp: MeasureInput) -> float | None:
        zc = inp.zone_counts.get(subject_id)
        counts = inp.rule_still_counts.get(rule.rule_id, inp.still_counts)  # a rule's own values (D46)
        still = counts.get(subject_id)
        if zc is None or zc.state == ZoneState.UNKNOWN or still is None:
            return None
        return float(still)


register(PeopleStillInZone())
