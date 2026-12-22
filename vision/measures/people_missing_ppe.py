"""people_missing_ppe: people in a zone missing at least one of the rule's safety kit items (D34, D38).

Preview. Unknown when the zone is Unknown or the kit check has no fresh result for those items
(camera unable to see, model not loaded, first check not done). Never 0 by default.
"""

from __future__ import annotations

from contracts.rules import RuleDef
from contracts.vision import ZoneState
from vision.measures.base import MeasureInput, register


class PeopleMissingPpe:
    name = "people_missing_ppe"

    def subjects(self, rule: RuleDef) -> tuple[str, ...]:
        return rule.zone_ids

    def value(self, rule: RuleDef, subject_id: str, inp: MeasureInput) -> float | None:
        zc = inp.zone_counts.get(subject_id)
        missing = inp.kit_counts.get(subject_id, {}).get(frozenset(rule.items))
        if zc is None or zc.state == ZoneState.UNKNOWN or missing is None:
            return None
        return float(missing)


register(PeopleMissingPpe())
