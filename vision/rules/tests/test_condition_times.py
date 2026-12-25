"""Condition start and end times of a fired rule (A-10), and the waiting list for the strip (A-11)."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from contracts.rules import Compare, RuleDef, Severity
from contracts.vision import ZoneCount, ZoneState
from vision.clock import FakeClock
from vision.measures import MeasureInput
from vision.rules.engine import END_CLEARED, END_UNKNOWN, ConditionEnd, RuleEngine, Waiting

T0 = datetime(2026, 1, 1, 14, 2, 10, tzinfo=UTC)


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
        "cooldown_seconds": 0,
        "clear_after_seconds": 30,
        "actions": [],
    }
    base.update(kw)
    return RuleDef.model_validate(base)


def _inp(clock: FakeClock, count: int | None) -> MeasureInput:
    now = clock.now()
    if count is None:
        zc = ZoneCount(zone_id="z1", ts=now, count=None, state=ZoneState.UNKNOWN)
    else:
        state = ZoneState.EMPTY if count == 0 else ZoneState.COVERED
        zc = ZoneCount(zone_id="z1", ts=now, count=count, state=state)
    return MeasureInput(ts=now, zone_counts={"z1": zc})


def _at(eng: RuleEngine, clock: FakeClock, count: int | None, secs: float = 0) -> int:
    clock.advance(secs)
    return len(eng.evaluate(_inp(clock, count)))


def test_start_is_the_start_of_the_waiting_time() -> None:
    clock = FakeClock(T0)
    eng = RuleEngine([_rule()], clock)
    eng.evaluate(_inp(clock, 0))
    clock.advance(60)
    (f,) = eng.evaluate(_inp(clock, 0))
    assert (f.condition_since, f.fired_at) == (T0, T0 + timedelta(seconds=60))


def test_unknown_while_waiting_restarts_the_start() -> None:
    clock = FakeClock(T0)
    eng = RuleEngine([_rule()], clock)
    _at(eng, clock, 0)
    _at(eng, clock, None, 40)
    restart = clock.now() + timedelta(seconds=5)
    _at(eng, clock, 0, 5)
    assert _at(eng, clock, 0, 59) == 0
    clock.advance(1)
    (f,) = eng.evaluate(_inp(clock, 0))
    assert f.condition_since == restart
    assert eng.take_ends() == []  # nothing fired before the gap, so nothing ended


def test_end_is_when_the_condition_turned_false() -> None:
    clock = FakeClock(T0)
    eng = RuleEngine([_rule()], clock)
    _at(eng, clock, 0)
    assert _at(eng, clock, 0, 60) == 1
    _at(eng, clock, 2, 150)
    stopped = clock.now()
    assert eng.take_ends() == []  # inside the clear time: a flicker may still come back
    _at(eng, clock, 2, 30)
    assert eng.take_ends() == [ConditionEnd("r1", "z1", stopped, END_CLEARED)]
    _at(eng, clock, 2, 30)
    assert eng.take_ends() == []  # once only


def test_flicker_inside_clear_time_does_not_end() -> None:
    clock = FakeClock(T0)
    eng = RuleEngine([_rule()], clock)
    _at(eng, clock, 0)
    _at(eng, clock, 0, 60)
    _at(eng, clock, 2, 10)
    _at(eng, clock, 0, 10)  # empty again: still going
    _at(eng, clock, 0, 60)
    assert eng.take_ends() == []


def test_camera_unknown_after_firing_ends_with_unknown() -> None:
    clock = FakeClock(T0)
    eng = RuleEngine([_rule()], clock)
    _at(eng, clock, 0)
    _at(eng, clock, 0, 60)
    _at(eng, clock, None, 20)
    lost = clock.now()
    _at(eng, clock, None, 5)
    _at(eng, clock, 0, 5)  # sees again and still empty: the first end stays, never "still going"
    assert eng.take_ends() == [ConditionEnd("r1", "z1", lost, END_UNKNOWN)]


def test_unknown_after_the_condition_stopped_keeps_the_stop_time() -> None:
    clock = FakeClock(T0)
    eng = RuleEngine([_rule()], clock)
    _at(eng, clock, 0)
    _at(eng, clock, 0, 60)
    _at(eng, clock, 2, 10)
    stopped = clock.now()
    _at(eng, clock, None, 5)
    assert eng.take_ends() == [ConditionEnd("r1", "z1", stopped, END_CLEARED)]


def test_a_new_episode_reports_its_own_end() -> None:
    clock = FakeClock(T0)
    eng = RuleEngine([_rule(for_seconds=0, clear_after_seconds=0)], clock)
    _at(eng, clock, 0)
    _at(eng, clock, 2, 10)
    _at(eng, clock, 0, 10)
    _at(eng, clock, 2, 10)
    assert [e.ended_at for e in eng.take_ends()] == [T0 + timedelta(seconds=10), T0 + timedelta(seconds=30)]


def test_waiting_lists_only_rules_not_fired() -> None:
    clock = FakeClock(T0)
    eng = RuleEngine([_rule()], clock)
    _at(eng, clock, 0)
    assert eng.waiting() == [Waiting("r1", "z1", T0, 60)]
    _at(eng, clock, 0, 60)
    assert eng.waiting() == []
