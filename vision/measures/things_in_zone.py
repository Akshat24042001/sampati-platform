"""vehicles_in_zone, animals_in_zone, people_near_vehicle. Unknown when the zone or the count is."""

from __future__ import annotations

from collections.abc import Callable

from contracts.rules import THING_MEASURES, RuleDef
from contracts.vision import ZoneState
from vision.measures.base import MeasureInput, ThingCounts, register

_PICK: dict[str, Callable[[ThingCounts], int]] = {
    "vehicles_in_zone": lambda c: c.vehicles,
    "animals_in_zone": lambda c: c.animals,
    "people_near_vehicle": lambda c: c.people_near_vehicle,
}


class ThingsInZone:
    def __init__(self, name: str) -> None:
        self.name = name

    def subjects(self, rule: RuleDef) -> tuple[str, ...]:
        return rule.zone_ids

    def value(self, rule: RuleDef, subject_id: str, inp: MeasureInput) -> float | None:
        zc = inp.zone_counts.get(subject_id)
        counts = inp.thing_counts.get(subject_id)
        if zc is None or zc.state == ZoneState.UNKNOWN or counts is None:
            return None
        return float(_PICK[self.name](counts))


for _name in THING_MEASURES:
    register(ThingsInZone(_name))
