"""Which zones the safety kit check watches, and for which item sets: those named by the
`people_missing_ppe` rules of the published version. A zone without such a rule costs nothing."""

from __future__ import annotations

from collections.abc import Iterable

from contracts.rules import RuleDef

PPE_MEASURE = "people_missing_ppe"

# zone id -> item sets asked for there (an empty set means every enabled item)
KitWants = dict[str, frozenset[frozenset[str]]]


def kit_wants(rules: Iterable[RuleDef]) -> KitWants:
    out: dict[str, set[frozenset[str]]] = {}
    for rule in rules:
        if rule.measure == PPE_MEASURE:
            for zone_id in rule.zone_ids:
                out.setdefault(zone_id, set()).add(frozenset(rule.items))
    return {z: frozenset(sets) for z, sets in out.items()}
