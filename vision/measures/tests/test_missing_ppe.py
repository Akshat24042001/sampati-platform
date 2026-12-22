"""people_missing_ppe (D38): the rule's item set picks the count; Unknown stays Unknown."""

from __future__ import annotations

from datetime import UTC, datetime

from contracts.rules import Compare, RuleDef, Severity
from contracts.vision import ZoneCount, ZoneState
from vision.measures import MeasureInput, get_measure

T0 = datetime(2026, 12, 22, tzinfo=UTC)


def _rule(items: tuple[str, ...]) -> RuleDef:
    return RuleDef(
        rule_id="r",
        version=1,
        name="Safety kit",
        measure="people_missing_ppe",
        zone_ids=("z",),
        items=items,
        compare=Compare.GT,
        value=0,
        for_seconds=10,
        severity=Severity.HIGH,
        cooldown_seconds=0,
    )


def _inp(state: ZoneState, kit: dict[frozenset[str], int | None]) -> MeasureInput:
    count = ZoneCount(zone_id="z", ts=T0, count=None if state == ZoneState.UNKNOWN else 2, state=state)
    return MeasureInput(ts=T0, zone_counts={"z": count}, kit_counts={"z": kit})


def test_value_is_the_count_for_the_rules_items() -> None:
    measure = get_measure("people_missing_ppe")
    kit: dict[frozenset[str], int | None] = {frozenset({"h"}): 1, frozenset({"h", "v"}): 2}
    assert measure.subjects(_rule(("h",))) == ("z",)
    assert measure.value(_rule(("h",)), "z", _inp(ZoneState.COVERED, kit)) == 1.0
    assert measure.value(_rule(("v", "h")), "z", _inp(ZoneState.COVERED, kit)) == 2.0


def test_unknown_when_not_checked_or_zone_unknown() -> None:
    measure = get_measure("people_missing_ppe")
    assert measure.value(_rule(("g",)), "z", _inp(ZoneState.COVERED, {})) is None
    assert measure.value(_rule(("h",)), "z", _inp(ZoneState.COVERED, {frozenset({"h"}): None})) is None
    assert measure.value(_rule(("h",)), "z", _inp(ZoneState.UNKNOWN, {frozenset({"h"}): 0})) is None
