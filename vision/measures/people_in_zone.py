"""people_in_zone: the smoothed count in a zone. Unknown when the zone is Unknown."""

from __future__ import annotations

from contracts.rules import Compare, RuleDef
from contracts.vision import ZoneState
from vision.measures.base import MeasureInput, register


class PeopleInZone:
    name = "people_in_zone"

    def subjects(self, rule: RuleDef) -> tuple[str, ...]:
        return rule.zone_ids

    def value(self, rule: RuleDef, subject_id: str, inp: MeasureInput) -> float | None:
        zc = inp.zone_counts.get(subject_id)
        if zc is None or zc.count is None or zc.state == ZoneState.UNKNOWN:
            return None
        fresh = inp.fresh_counts.get(subject_id)
        if rule.compare in (Compare.GT, Compare.GTE) and fresh is not None:
            return float(max(zc.count, fresh))
        return float(zc.count)


register(PeopleInZone())
