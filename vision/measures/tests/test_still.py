"""People not moving in a zone (D34, D37): fake tracks, fake clock."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from contracts.rules import Compare, RuleDef, RuleStill, Severity
from contracts.vision import Box, Point, Track, ZoneCount, ZoneDef, ZoneState
from vision.clock import FakeClock
from vision.measures import MeasureInput, get_measure
from vision.measures.still_watch import StillConfig, StillSet, StillWatcher
from vision.rules.engine import RuleEngine

T0 = datetime(2026, 1, 1, tzinfo=UTC)
WINDOW = 10.0
STEP = 0.5  # two checks a second
ZONE = (Point(x=0.0, y=0.0), Point(x=1.0, y=0.0), Point(x=1.0, y=1.0), Point(x=0.0, y=1.0))
W, H = 1280, 720


def _track(tid: int, x: float, y: float) -> Track:
    return Track(track_id=tid, box=Box(x1=x - 0.05, y1=y - 0.3, x2=x + 0.05, y2=y), confidence=0.9)


def _watcher() -> StillWatcher:
    return StillWatcher(StillConfig(window_seconds=WINDOW, move_limit=0.05, keep_lost_seconds=2.0))


def _run(w: StillWatcher, seconds: float, start: float, tracks_at: object) -> list[int | None]:
    """Feed frames for `seconds` from `start`; returns the zone count after each frame."""
    out: list[int | None] = []
    n = int(seconds / STEP)
    for i in range(n):
        t = start + i * STEP
        tracks = tracks_at(t)  # type: ignore[operator]
        w.observe(T0 + timedelta(seconds=t), tracks, W, H)
        out.append(w.count_in(ZONE))
    return out


def test_still_person_counted_only_after_a_whole_window() -> None:
    w = _watcher()
    counts = _run(w, 15, 0, lambda t: [_track(1, 0.5, 0.8)])
    assert counts[0] is None  # warming up: Unknown, never 0
    assert counts[int(WINDOW / STEP)] == 1
    assert counts[-1] == 1


def test_walking_person_is_not_counted() -> None:
    w = _watcher()
    counts = _run(w, 30, 0, lambda t: [_track(1, 0.1 + t * 0.02, 0.8)])
    assert set(counts[int(WINDOW / STEP) :]) == {0}


def test_jitter_within_the_limit_is_still() -> None:
    w = _watcher()
    jitter = [0.0, 0.01, -0.01, 0.015, -0.005]
    counts = _run(w, 20, 0, lambda t: [_track(1, 0.5 + jitter[int(t / STEP) % 5], 0.8 + jitter[int(t) % 5])])
    assert counts[-1] == 1


def test_unhealthy_camera_gives_unknown_and_warms_up_again() -> None:
    w = _watcher()
    _run(w, 15, 0, lambda t: [_track(1, 0.5, 0.8)])
    w.observe(T0 + timedelta(seconds=15), None, W, H)
    assert w.count_in(ZONE) is None
    counts = _run(w, 5, 16, lambda t: [_track(1, 0.5, 0.8)])
    assert set(counts) == {None}


def test_id_switch_never_adds_a_still_person() -> None:
    w = _watcher()
    _run(w, 15, 0, lambda t: [_track(1, 0.5, 0.8)])
    after = _run(w, 15, 15, lambda t: [_track(2, 0.5, 0.8)])
    assert max(c for c in after if c is not None) <= 1
    assert after[0] == 0  # the new id has no history yet
    assert after[-1] == 1
    switching = _run(_watcher(), 30, 0, lambda t: [_track(int(t // 3), 0.1 + t * 0.02, 0.8)])
    assert set(switching[int(WINDOW / STEP) :]) == {0}


def test_short_occlusion_keeps_the_history() -> None:
    w = _watcher()
    _run(w, 15, 0, lambda t: [_track(1, 0.5, 0.8)])
    assert _run(w, 1, 15, lambda t: [])[-1] == 0
    assert _run(w, 1, 16, lambda t: [_track(1, 0.5, 0.8)])[0] == 1


def _input(clock: FakeClock, still: int | None) -> MeasureInput:
    zc = ZoneCount(zone_id="z1", ts=clock.now(), count=1, state=ZoneState.COVERED)
    return MeasureInput(ts=clock.now(), zone_counts={"z1": zc}, still_counts={"z1": still})


def test_measure_is_unknown_without_a_count_or_zone() -> None:
    measure = get_measure("people_still_in_zone")
    rule = _rule()
    clock = FakeClock(T0)
    assert measure.value(rule, "z1", _input(clock, None)) is None
    assert measure.value(rule, "z1", MeasureInput(ts=T0, still_counts={"z1": 2})) is None
    assert measure.value(rule, "z1", _input(clock, 2)) == 2.0


def _rule() -> RuleDef:
    return RuleDef(
        rule_id="r1",
        version=1,
        name="No movement",
        measure="people_still_in_zone",
        zone_ids=("z1",),
        compare=Compare.GT,
        value=0,
        for_seconds=600,
        severity=Severity.MEDIUM,
        cooldown_seconds=0,
    )


def test_rule_fires_after_ten_minutes_and_clears() -> None:
    clock = FakeClock(T0)
    engine = RuleEngine([_rule()], clock)
    assert engine.evaluate(_input(clock, 1)) == []
    clock.advance(599)
    assert engine.evaluate(_input(clock, 1)) == []
    clock.advance(1)
    fired = engine.evaluate(_input(clock, 1))
    assert len(fired) == 1 and fired[0].measure == "people_still_in_zone"
    assert engine.cleared(_input(clock, None)) == []  # Unknown never clears
    assert engine.cleared(_input(clock, 0)) == [("r1", "z1")]


def _zone_def() -> ZoneDef:
    return ZoneDef(zone_id="z1", camera_ids=("c1",), name="Desk", polygon=ZONE, min_people=0)


def test_a_rule_with_its_own_values_counts_with_its_own_watcher() -> None:
    """D46: a strict rule (long window) still waits while the camera's own 4 s window counts."""
    base = StillConfig(window_seconds=4.0, move_limit=0.05, keep_lost_seconds=2.0)
    strict = _rule().model_copy(
        update={"rule_id": "strict", "still": RuleStill(window_seconds=10, move_limit=0.03)}
    )
    same = _rule().model_copy(
        update={"rule_id": "same", "still": RuleStill(window_seconds=4.0, move_limit=0.05)}
    )
    watchers = StillSet(base, [_rule(), strict, same])
    zones = [_zone_def()]
    for i in range(int(6 / STEP)):  # six seconds of a person sitting still
        watchers.observe(T0 + timedelta(seconds=i * STEP), [_track(1, 0.5, 0.8)], W, H)
    own, per_rule = watchers.counts(zones)
    assert own == {"z1": 1}
    assert per_rule == {"strict": {"z1": None}}  # warming up for its 10 s; "same" uses the camera's
    rule = strict
    inp = MeasureInput(
        ts=T0,
        zone_counts={"z1": ZoneCount(zone_id="z1", ts=T0, count=1, state=ZoneState.COVERED)},
        still_counts=own,
        rule_still_counts=per_rule,
    )
    measure = get_measure("people_still_in_zone")
    assert measure.value(rule, "z1", inp) is None
    assert measure.value(_rule(), "z1", inp) == 1.0
    watchers.set_rules([_rule()])
    assert watchers.counts(zones)[1] == {}
