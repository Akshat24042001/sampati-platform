"""Rule time windows and permit gating (D42, D43)."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from zoneinfo import ZoneInfo

import pytest
from pydantic import ValidationError

from contracts.rules import Compare, RuleDef, RuleWindow, Severity
from contracts.vision import ZoneCount, ZoneState
from vision.clock import FakeClock
from vision.measures import MeasureInput
from vision.rules.engine import RuleEngine
from vision.rules.window import in_window

MON, TUE, SAT, SUN = 0, 1, 5, 6
MONDAY = datetime(2026, 12, 21)  # a Monday
KOLKATA = ZoneInfo("Asia/Kolkata")


def _at(day_offset: int, hour: int, minute: int = 0) -> datetime:
    return MONDAY + timedelta(days=day_offset, hours=hour, minutes=minute)


def _w(days: tuple[int, ...], start: str, end: str) -> RuleWindow:
    return RuleWindow(days=days, start=start, end=end)


def test_monday_fixture_is_monday() -> None:
    assert MONDAY.weekday() == MON


def test_none_is_always() -> None:
    assert in_window(None, _at(3, 3))


def test_same_day_window() -> None:
    w = _w((MON,), "09:00", "17:00")
    assert not in_window(w, _at(0, 8, 59))
    assert in_window(w, _at(0, 9))
    assert in_window(w, _at(0, 16, 59))
    assert not in_window(w, _at(0, 17))
    assert not in_window(w, _at(1, 10))  # Tuesday not picked


def test_midnight_crossing_belongs_to_start_day() -> None:
    w = _w((MON,), "22:00", "06:00")
    assert not in_window(w, _at(0, 21, 59))
    assert in_window(w, _at(0, 23))
    assert in_window(w, _at(1, 5, 59))
    assert not in_window(w, _at(1, 6))
    assert not in_window(w, _at(1, 23))  # Tuesday not in days
    assert not in_window(w, _at(0, 3))  # Monday early morning belongs to Sunday


def test_crossing_from_sunday_into_monday() -> None:
    w = _w((SUN,), "22:00", "06:00")
    assert in_window(w, _at(0, 2))
    assert not in_window(w, _at(1, 2))


def test_all_days() -> None:
    w = _w(tuple(range(7)), "00:00", "00:00")
    for day in range(7):
        assert in_window(w, _at(day, 0))
        assert in_window(w, _at(day, 13, 30))
        assert in_window(w, _at(day, 23, 59))


def test_utc_time_read_in_site_zone_without_dst() -> None:
    # Asia/Kolkata is UTC+05:30 all year (no daylight saving).
    w = _w((MON,), "09:00", "17:00")
    utc = datetime(2026, 12, 21, 3, 30, tzinfo=UTC)  # 09:00 in Kolkata
    assert in_window(w, utc.astimezone(KOLKATA))
    assert not in_window(w, (utc - timedelta(minutes=1)).astimezone(KOLKATA))
    june = datetime(2026, 6, 22, 3, 30, tzinfo=UTC)  # a Monday in summer, same offset
    assert in_window(w, june.astimezone(KOLKATA))


@pytest.mark.parametrize(
    ("days", "start", "end"),
    [((), "09:00", "17:00"), ((0, 0), "09:00", "17:00"), ((7,), "09:00", "17:00"), ((0,), "9:00", "17:00")],
)
def test_bad_windows_refused(days: tuple[int, ...], start: str, end: str) -> None:
    with pytest.raises(ValidationError):
        RuleWindow(days=days, start=start, end=end)


def _rule(**kw: object) -> RuleDef:
    base: dict[str, object] = {
        "rule_id": "r1",
        "version": 1,
        "name": "Store",
        "measure": "people_in_zone",
        "zone_ids": ("z1",),
        "compare": Compare.GTE,
        "value": 1,
        "for_seconds": 10,
        "severity": Severity.HIGH,
        "cooldown_seconds": 0,
    }
    base.update(kw)
    return RuleDef.model_validate(base)


def _inp(clock: FakeClock, count: int) -> MeasureInput:
    zc = ZoneCount(zone_id="z1", ts=clock.now(), count=count, state=ZoneState.COVERED)
    return MeasureInput(ts=clock.now(), zone_counts={"z1": zc})


def _fires(eng: RuleEngine, clock: FakeClock, secs: float = 0, count: int = 1) -> int:
    clock.advance(secs)
    return len(eng.evaluate(_inp(clock, count)))


def test_engine_never_fires_outside_window() -> None:
    clock = FakeClock(datetime(2026, 12, 21, 12, tzinfo=KOLKATA))  # Monday noon
    eng = RuleEngine([_rule(window=_w((MON,), "22:00", "06:00"))], clock, KOLKATA)
    assert _fires(eng, clock) == 0
    assert _fires(eng, clock, 3600) == 0
    assert ("r1", "z1") in eng.cleared(_inp(clock, 1))


def test_engine_fires_inside_window_and_ends_at_window_end() -> None:
    clock = FakeClock(datetime(2026, 12, 22, 5, 59, 40, tzinfo=KOLKATA))  # Tuesday 05:59:40
    eng = RuleEngine([_rule(window=_w((MON,), "22:00", "06:00"), for_seconds=30)], clock, KOLKATA)
    assert _fires(eng, clock) == 0
    assert _fires(eng, clock, 19) == 0  # 05:59:59, still inside
    assert _fires(eng, clock, 1) == 0  # 06:00: off, the episode ends
    assert ("r1", "z1") in eng.cleared(_inp(clock, 1))


def test_engine_window_fires_after_for_seconds() -> None:
    clock = FakeClock(datetime(2026, 12, 21, 23, tzinfo=KOLKATA))
    eng = RuleEngine([_rule(window=_w((MON,), "22:00", "06:00"))], clock, KOLKATA)
    assert _fires(eng, clock) == 0
    assert _fires(eng, clock, 10) == 1
    assert eng.cleared(_inp(clock, 1)) == []


def test_permit_without_alerts_only_when_no_permit() -> None:
    clock = FakeClock(datetime(2026, 12, 21, tzinfo=UTC))
    eng = RuleEngine([_rule(permit="without", for_seconds=0)], clock)
    eng.set_open_permits({"z1"})
    assert _fires(eng, clock) == 0
    assert ("r1", "z1") in eng.cleared(_inp(clock, 1))
    eng.set_open_permits(set())  # permit closed or expired
    assert _fires(eng, clock, 1) == 1


def test_permit_with_alerts_only_while_permit_open() -> None:
    clock = FakeClock(datetime(2026, 12, 21, tzinfo=UTC))
    eng = RuleEngine([_rule(permit="with", compare=Compare.EQ, value=1)], clock)
    assert _fires(eng, clock) == 0
    assert _fires(eng, clock, 20) == 0
    eng.set_open_permits({"z1"})
    assert _fires(eng, clock, 1) == 0  # the condition starts now
    assert _fires(eng, clock, 10) == 1
    eng.set_open_permits(set())
    assert ("r1", "z1") in eng.cleared(_inp(clock, 1))


def test_permit_rule_needs_a_zone() -> None:
    with pytest.raises(ValidationError):
        _rule(permit="with", zone_ids=())
