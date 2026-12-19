"""Rule engine tests with a fake clock."""

from __future__ import annotations

from datetime import UTC, datetime

import pytest

from contracts.rules import Compare, RuleDef, Severity
from contracts.vision import CameraHealth, HealthReason, ZoneCount, ZoneState
from vision.clock import FakeClock
from vision.measures import MeasureInput
from vision.rules.engine import RuleEngine

T0 = datetime(2026, 1, 1, tzinfo=UTC)


def _rule(**kw: object) -> RuleDef:
    base: dict[str, object] = {
        "rule_id": "r1",
        "version": 1,
        "name": "Boiler",
        "measure": "people_in_zone",
        "zone_ids": ("z1",),
        "compare": Compare.LT,
        "value": 1,
        "for_seconds": 60,
        "severity": Severity.HIGH,
        "cooldown_seconds": 600,
        "actions": [],
    }
    base.update(kw)
    return RuleDef.model_validate(base)


def _zone(clock: FakeClock, count: int | None) -> MeasureInput:
    now = clock.now()
    if count is None:
        zc = ZoneCount(zone_id="z1", ts=now, count=None, state=ZoneState.UNKNOWN)
    else:
        state = ZoneState.EMPTY if count == 0 else ZoneState.COVERED
        zc = ZoneCount(zone_id="z1", ts=now, count=count, state=state)
    return MeasureInput(ts=now, zone_counts={"z1": zc})


def _step(eng: RuleEngine, clock: FakeClock, count: int | None, secs: float = 0) -> int:
    clock.advance(secs)
    return len(eng.evaluate(_zone(clock, count)))


def test_fires_once_after_for_seconds() -> None:
    clock = FakeClock(T0)
    eng = RuleEngine([_rule()], clock)
    assert _step(eng, clock, 0) == 0
    assert _step(eng, clock, 0, 59) == 0
    assert _step(eng, clock, 0, 1) == 1
    assert _step(eng, clock, 0, 30) == 0


def test_firing_explains_itself() -> None:
    clock = FakeClock(T0)
    eng = RuleEngine([_rule()], clock)
    eng.evaluate(_zone(clock, 0))
    clock.advance(60)
    (f,) = eng.evaluate(_zone(clock, 0))
    assert (f.subject_id, f.value, f.threshold, f.condition_since, f.fired_at) == (
        "z1",
        0.0,
        1.0,
        T0,
        clock.now(),
    )


def test_cooldown_then_new_episode_fires_again() -> None:
    clock = FakeClock(T0)
    eng = RuleEngine([_rule(for_seconds=0)], clock)
    assert _step(eng, clock, 0) == 1
    assert _step(eng, clock, 2) == 0  # recovered
    assert _step(eng, clock, 0, 10) == 0  # new episode inside cooldown
    assert _step(eng, clock, 2, 10) == 0
    assert _step(eng, clock, 0, 700) == 1  # cooldown over


def test_never_fires_while_unknown_and_unknown_resets_timer() -> None:
    clock = FakeClock(T0)
    eng = RuleEngine([_rule()], clock)
    assert _step(eng, clock, 0) == 0
    assert _step(eng, clock, 0, 50) == 0
    assert _step(eng, clock, None, 5) == 0
    assert _step(eng, clock, 0, 5) == 0  # timer restarted
    assert _step(eng, clock, None, 500) == 0
    assert _step(eng, clock, 0) == 0
    assert _step(eng, clock, 0, 59) == 0
    assert _step(eng, clock, 0, 1) == 1


def test_camera_health_event_on_health_loss() -> None:
    clock = FakeClock(T0)
    rule = _rule(
        rule_id="c1", measure="camera_health", zone_ids=(), camera_ids=("cam1",), value=1, for_seconds=30
    )
    eng = RuleEngine([rule], clock)

    def health(reason: HealthReason | None) -> MeasureInput:
        return MeasureInput(
            ts=clock.now(),
            camera_health={"cam1": CameraHealth(camera_id="cam1", ts=clock.now(), reason=reason)},
        )

    assert eng.evaluate(health(None)) == []
    clock.advance(10)
    assert eng.evaluate(health(HealthReason.NO_FRAMES)) == []
    clock.advance(30)
    (f,) = eng.evaluate(health(HealthReason.NO_FRAMES))
    assert f.subject_id == "cam1" and f.value == 0.0


def test_unknown_measure_and_schedule_rejected() -> None:
    clock = FakeClock(T0)
    with pytest.raises(ValueError, match="unknown measure"):
        RuleEngine([_rule(measure="helmet_missing")], clock)
    with pytest.raises(ValueError, match="schedule"):
        RuleEngine([_rule(schedule="weekdays")], clock)


def test_replace_rules_keeps_state_for_unchanged_version() -> None:
    clock = FakeClock(T0)
    eng = RuleEngine([_rule()], clock)
    _step(eng, clock, 0)
    eng.replace_rules([_rule()])
    assert _step(eng, clock, 0, 60) == 1
    eng.replace_rules([_rule(version=2)])
    assert _step(eng, clock, 0, 1) == 0  # state reset, episode starts again


def test_rule_def_reads_blueprint_json() -> None:
    r = RuleDef.model_validate(
        {
            "rule_id": "r",
            "version": 1,
            "name": "n",
            "measure": "people_in_zone",
            "zone_ids": ["z"],
            "compare": "lt",
            "value": 1,
            "for_seconds": 180,
            "schedule": "every_shift",
            "severity": "high",
            "cooldown_seconds": 600,
            "actions": [
                {
                    "after_seconds": 300,
                    "to": "role:plant_manager",
                    "by": ["whatsapp"],
                    "if": "not_acknowledged",
                }
            ],
        }
    )
    assert r.actions[0].if_ == "not_acknowledged"


def test_cleared_only_when_known_and_condition_false() -> None:
    clock = FakeClock(T0)
    engine = RuleEngine([_rule()], clock)
    assert engine.cleared(_zone(clock, 0)) == []  # still empty
    assert engine.cleared(_zone(clock, None)) == []  # Unknown never closes anything
    assert engine.cleared(_zone(clock, 2)) == [("r1", "z1")]
