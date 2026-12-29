"""Alerts about people who are there must be quick and must not lose somebody running (D71)."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta

import pytest

from contracts.rules import Compare, RuleDef, Severity
from contracts.vision import Box, Detection, Point, ZoneCount, ZoneDef, ZoneState
from vision.measures import MeasureInput, get_measure
from vision.setup_reader import SettingRow, checks_for, track_config
from vision.track.bytetrack import ByteTrackTracker, TrackConfig
from vision.zones.counter import ZoneCounter

START = datetime(2026, 1, 1, tzinfo=UTC)
STEP = timedelta(seconds=0.5)
INSIDE = Box(x1=0.4, y1=0.3, x2=0.5, y2=0.7)


def _counter() -> ZoneCounter:
    corners = ((0.0, 0.0), (1.0, 0.0), (1.0, 1.0), (0.0, 1.0))
    zone = ZoneDef(
        zone_id="z",
        name="Gate",
        polygon=tuple(Point(x=x, y=y) for x, y in corners),
        camera_ids=("a",),
        min_people=0,
        max_people=0,
    )
    return ZoneCounter(zone, 3.0, 4.0)


def _rule(compare: Compare) -> RuleDef:
    return RuleDef(
        rule_id="r",
        version=1,
        name="r",
        measure="people_in_zone",
        zone_ids=("z",),
        compare=compare,
        value=0,
        for_seconds=0,
        severity=Severity.HIGH,
    )


def _value(compare: Compare, held: int, fresh: int | None) -> float | None:
    count = ZoneCount(zone_id="z", ts=START, count=held, state=ZoneState.COVERED)
    inp = MeasureInput(ts=START, zone_counts={"z": count}, fresh_counts={"z": fresh})
    return get_measure("people_in_zone").value(_rule(compare), "z", inp)


def _play(seen: list[bool]) -> list[tuple[int | None, int | None]]:
    """(count on the screens, newest count) after each check, two checks a second."""
    zc, out = _counter(), []
    for i, there in enumerate(seen):
        now = START + i * STEP
        zc.observe("a", now, [INSIDE] if there else [])
        out.append((zc.snapshot(now).count, zc.fresh(now)))
    return out


def test_an_entry_is_known_after_two_checks_while_the_screens_wait() -> None:
    out = _play([False] * 10 + [True] * 3)
    assert out[11] == (0, 1)


def test_one_wrong_picture_is_still_ignored() -> None:
    assert all(fresh in (0, None) for _, fresh in _play([False] * 10 + [True] + [False] * 6))


def test_a_camera_that_cannot_see_has_no_newest_count() -> None:
    zc = _counter()
    for i in range(10):
        zc.observe("a", START + i * STEP, [INSIDE])
    zc.observe("a", START + 10 * STEP, None)
    assert zc.fresh(START + 10 * STEP) is None


def test_only_rules_about_people_being_there_use_the_newest_count() -> None:
    assert _value(Compare.GT, held=0, fresh=1) == 1.0
    assert _value(Compare.GT, held=1, fresh=0) == 1.0  # a short dip does not end it
    assert _value(Compare.LT, held=0, fresh=1) == 0.0
    assert _value(Compare.GT, held=0, fresh=None) == 0.0


def _run_past(tracker: ByteTrackTracker, confidence: float) -> int:
    """Checks in which somebody running past, far apart each time, is followed."""
    boxes = [Box(x1=x, y1=0.3, x2=x + 0.1, y2=0.7) for x in (0.1, 0.35, 0.6, 0.85)]
    return sum(len(tracker.update([Detection(box=b, confidence=confidence)], 640, 480)) for b in boxes)


def test_somebody_running_is_counted_in_every_check() -> None:
    assert _run_past(ByteTrackTracker(), 0.9) == 0  # the library's own way loses them
    assert _run_past(ByteTrackTracker.for_camera(TrackConfig(), 2.0), 0.9) == 4


def test_the_start_score_setting_decides_who_is_followed() -> None:
    strict = ByteTrackTracker.for_camera(TrackConfig(start_confidence=0.7), 2.0)
    assert _run_past(strict, 0.65) == 0
    assert _run_past(ByteTrackTracker.for_camera(TrackConfig(), 2.0), 0.65) == 4


def test_tracking_settings_and_zone_speed_are_read() -> None:
    camera, zone = uuid.uuid4(), uuid.uuid4()
    rows = [
        SettingRow("track.start_confidence", "site", None, 0.6),
        SettingRow("track.start_confidence", "camera", camera, 0.8),
        SettingRow("track.match_overlap", "site", None, 0.3),
        SettingRow("zone.min_checks_per_second", "zone", zone, 5.0),
    ]
    assert track_config(rows, camera) == TrackConfig(0.8, 0.3, 2.0)
    assert checks_for(rows, camera, [zone]) == pytest.approx(5.0)
    assert checks_for(rows, camera, []) == pytest.approx(2.0)
