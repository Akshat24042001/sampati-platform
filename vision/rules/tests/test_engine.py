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


def _fires(eng: RuleEngine, clock: FakeClock, count: int | None, secs: float = 0) -> list[bool]:
    """The `repeat` flag of each firing of this step."""
    clock.advance(secs)
    return [f.repeat for f in eng.evaluate(_zone(clock, count))]


def test_cooldown_then_new_episode_fires_again() -> None:
    clock = FakeClock(T0)
    eng = RuleEngine([_rule(for_seconds=0)], clock)
    assert _fires(eng, clock, 0) == [False]
    assert _fires(eng, clock, 2) == []  # recovered
    assert _fires(eng, clock, 0, 10) == [True]  # new episode inside cooldown: a repeat, no new incident
    assert _fires(eng, clock, 2, 10) == []
    assert _fires(eng, clock, 0, 700) == [False]  # cooldown over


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


def test_flicker_shorter_than_clear_after_keeps_one_episode() -> None:
    clock = FakeClock(T0)
    eng = RuleEngine([_rule(for_seconds=0, cooldown_seconds=0, clear_after_seconds=60)], clock)
    assert _fires(eng, clock, 0) == [False]
    assert _fires(eng, clock, 2, 1) == []  # someone walks in for 30 s
    assert eng.cleared(_zone(clock, 2)) == []  # not cleared yet: the incident stays open
    assert _fires(eng, clock, 0, 30) == []  # empty again: same episode, no new firing
    assert _fires(eng, clock, 2, 1) == []
    clock.advance(60)
    assert _fires(eng, clock, 2) == []
    assert eng.cleared(_zone(clock, 2)) == [("r1", "z1")]  # false for 60 s: over
    assert _fires(eng, clock, 0, 1) == [False]  # a real new episode


def test_unknown_after_firing_keeps_the_episode() -> None:
    clock = FakeClock(T0)
    eng = RuleEngine([_rule(for_seconds=0, cooldown_seconds=0, clear_after_seconds=0)], clock)
    assert _fires(eng, clock, 0) == [False]
    assert _fires(eng, clock, None, 5) == []
    assert _fires(eng, clock, 0, 5) == []  # still the same episode


def test_repeats_inside_cooldown_count_on_the_first() -> None:
    clock = FakeClock(T0)
    eng = RuleEngine([_rule(for_seconds=0, cooldown_seconds=1800, clear_after_seconds=0)], clock)
    seen: list[bool] = []
    for _ in range(4):  # every 10 minutes, like a seated worker who moves now and then
        seen += _fires(eng, clock, 0)
        seen += _fires(eng, clock, 2, 1)
        clock.advance(599)
    assert seen == [False, True, True, False]  # 18:06 new, 18:16 and 18:26 repeats, 18:36 new


def test_max_per_hour_caps_new_incidents_in_a_rolling_hour() -> None:
    clock = FakeClock(T0)
    eng = RuleEngine([_rule(for_seconds=0, cooldown_seconds=0, clear_after_seconds=0, max_per_hour=2)], clock)
    seen: list[bool] = []
    for _ in range(4):  # every 15 minutes
        seen += _fires(eng, clock, 0)
        seen += _fires(eng, clock, 2, 1)
        clock.advance(899)
    assert seen == [False, False, True, True]
    seen = _fires(eng, clock, 0, 1)  # 61 minutes after the first: one place is free again
    assert seen == [False]


def test_no_cap_and_no_cooldown_fire_every_episode() -> None:
    clock = FakeClock(T0)
    eng = RuleEngine([_rule(for_seconds=0, cooldown_seconds=None, clear_after_seconds=None)], clock)
    assert _fires(eng, clock, 0) == [False]
    assert _fires(eng, clock, 2, 1) == []
    assert _fires(eng, clock, 0, 1) == [False]
