"""A switched-off rule is off at any time of day."""

from __future__ import annotations

from datetime import UTC, datetime

from contracts.rules import RuleDef
from vision.clock import SystemClock
from vision.rules.engine import RuleEngine


def test_switched_off_rule_is_off() -> None:
    body: dict[str, object] = {
        "rule_id": "r1",
        "version": 1,
        "name": "r",
        "measure": "people_in_zone",
        "zone_ids": ("z",),
        "compare": "gt",
        "value": 0,
        "for_seconds": 0,
        "severity": "low",
    }
    on = RuleDef.model_validate(body)
    off = RuleDef.model_validate({**body, "enabled": False})
    engine = RuleEngine([on], SystemClock())
    assert engine.is_on(on, "z", datetime.now(UTC))
    assert not engine.is_on(off, "z", datetime.now(UTC))
