"""A zone is only an area (D51): its limits come only from its people rules."""

from __future__ import annotations

from contracts.rules import Compare, RuleDef, Severity, zone_limits


def _rule(zone: str, compare: Compare, value: float, measure: str = "people_in_zone") -> RuleDef:
    return RuleDef(
        rule_id=f"{zone}-{compare}-{value}", version=1, name="r", measure=measure, zone_ids=(zone,),
        compare=compare, value=value, for_seconds=0, severity=Severity.HIGH,
    )  # fmt: skip


def test_a_zone_without_rules_has_no_limits() -> None:
    assert zone_limits("a", []) == (0, None)
    assert zone_limits("a", [_rule("b", Compare.GT, 0)]) == (0, None)
    assert zone_limits("a", [_rule("a", Compare.GT, 0, "people_still_in_zone")]) == (0, None)


def test_people_rules_set_the_limits_and_conflicts_give_none() -> None:
    assert zone_limits("a", [_rule("a", Compare.GT, 0)]) == (0, 0)
    assert zone_limits("a", [_rule("a", Compare.LT, 2), _rule("a", Compare.GT, 5)]) == (2, 5)
    assert zone_limits("a", [_rule("a", Compare.GT, 0), _rule("a", Compare.LT, 1)]) is None
