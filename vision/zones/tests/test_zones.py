import time
from datetime import UTC, datetime, timedelta

import pytest

from contracts.vision import Box, Point, ZoneDef, ZoneState
from vision.clock import FakeClock
from vision.zones.counter import (
    MedianSmoother,
    ZoneCounter,
    combine_cameras,
    drop_ignored,
    raw_count,
    zone_state,
)
from vision.zones.geometry import point_in_polygon

START = datetime(2026, 1, 1, tzinfo=UTC)


def sq(x1: float, y1: float, x2: float, y2: float) -> list[Point]:
    return [Point(x=x1, y=y1), Point(x=x2, y=y1), Point(x=x2, y=y2), Point(x=x1, y=y2)]


def zone(min_people: int = 1, max_people: int | None = None, cams: tuple[str, ...] = ("a",)) -> ZoneDef:
    return ZoneDef(
        zone_id="z",
        name="Z",
        polygon=tuple(sq(0.2, 0.2, 0.8, 0.8)),
        camera_ids=cams,
        min_people=min_people,
        max_people=max_people,
    )


def person(cx: float, bottom: float) -> Box:
    return Box(x1=cx - 0.02, y1=bottom - 0.1, x2=cx + 0.02, y2=bottom)


def test_geometry_edge_vertex_outside() -> None:
    poly = sq(0.2, 0.2, 0.8, 0.8)
    assert point_in_polygon(Point(x=0.5, y=0.8), poly)  # on the line
    assert point_in_polygon(Point(x=0.2, y=0.2), poly)  # vertex
    assert point_in_polygon(Point(x=0.5, y=0.5), poly)
    assert not point_in_polygon(Point(x=0.9, y=0.5), poly)
    assert not point_in_polygon(Point(x=0.5, y=0.81), poly)


def test_concave_polygon() -> None:
    poly = [
        Point(x=0.0, y=0.0),
        Point(x=1.0, y=0.0),
        Point(x=1.0, y=1.0),
        Point(x=0.5, y=0.2),
        Point(x=0.0, y=1.0),
    ]
    assert point_in_polygon(Point(x=0.1, y=0.5), poly)
    assert not point_in_polygon(Point(x=0.5, y=0.6), poly)  # in the notch


def test_foot_on_zone_line_counts() -> None:
    assert raw_count([person(0.5, 0.8)], zone()) == 1


def test_two_overlapping_people_both_counted() -> None:
    a = Box(x1=0.40, y1=0.3, x2=0.50, y2=0.6)
    b = Box(x1=0.42, y1=0.3, x2=0.54, y2=0.62)
    assert raw_count([a, b], zone()) == 2


def test_ignore_areas() -> None:
    boxes = [person(0.3, 0.5), person(0.6, 0.5)]
    kept = drop_ignored(boxes, [sq(0.5, 0.4, 0.7, 0.6)])
    assert kept == [boxes[0]]


def test_hidden_feet_known_limitation() -> None:
    # Known limitation: a person standing in the zone behind a machine has the box cut at the
    # machine edge, so the "foot" is the visible bottom. Current behaviour: counted where the
    # visible bottom is. Here the visible bottom (0.85) is outside a zone ending at 0.8.
    z = zone()
    real_feet_inside = Box(x1=0.4, y1=0.5, x2=0.5, y2=0.75)
    cut_at_machine_edge = Box(x1=0.4, y1=0.5, x2=0.5, y2=0.85)
    assert raw_count([real_feet_inside], z) == 1
    assert raw_count([cut_at_machine_edge], z) == 0


STEP_SECONDS = 0.2


def warm(s: MedianSmoother, clock: FakeClock, count: int, seconds: float = 2.0) -> None:
    """Feed one count for a whole window so the smoother may give a value."""
    end = clock.now() + timedelta(seconds=seconds)
    while clock.now() <= end:
        s.add(clock.now(), count)
        clock.advance(STEP_SECONDS)


def warm_counter(
    zc: ZoneCounter, clock: FakeClock, boxes: dict[str, list[Box] | None], seconds: float = 2.0
) -> None:
    end = clock.now() + timedelta(seconds=seconds)
    while clock.now() <= end:
        for cam, b in boxes.items():
            zc.observe(cam, clock.now(), b)
        clock.advance(STEP_SECONDS)


def test_no_value_until_a_whole_window_is_covered() -> None:
    """Right after a start the tracker has not confirmed people: an early 0 must not become Empty."""
    clock = FakeClock(START)
    s = MedianSmoother(2.0)
    for _ in range(9):  # 0.0 to 1.6 s: less than the window
        s.add(clock.now(), 0)
        clock.advance(STEP_SECONDS)
    assert s.value(clock.now()) is None
    s.add(clock.now(), 0)
    clock.advance(STEP_SECONDS)
    assert s.value(clock.now()) == 0


def test_a_gap_longer_than_the_window_starts_the_warm_up_again() -> None:
    clock = FakeClock(START)
    s = MedianSmoother(2.0)
    warm(s, clock, 1)
    assert s.value(clock.now()) == 1
    clock.advance(5.0)
    s.add(clock.now(), 0)
    assert s.value(clock.now()) is None


def test_clear_starts_the_warm_up_again() -> None:
    clock = FakeClock(START)
    s = MedianSmoother(2.0)
    warm(s, clock, 1)
    s.clear()
    s.add(clock.now(), 0)
    assert s.value(clock.now()) is None


def test_one_missed_frame_does_not_change_count() -> None:
    clock = FakeClock(START)
    s = MedianSmoother(2.0)
    warm(s, clock, 1)
    for c in (1, 1, 0, 1, 1):
        s.add(clock.now(), c)
        clock.advance(0.2)
    assert s.value(clock.now()) == 1


def test_window_expiry_gives_none() -> None:
    clock = FakeClock(START)
    s = MedianSmoother(2.0)
    warm(s, clock, 3)
    last = clock.now() - timedelta(seconds=STEP_SECONDS)
    assert s.value(last) == 3
    clock.advance(2.0 - STEP_SECONDS)  # the last sample is now exactly now - window: outside (open edge)
    assert s.value(clock.now()) is None


def test_combine_cameras() -> None:
    assert combine_cameras({"a": 2, "b": 1}) == (2, False)
    assert combine_cameras({"a": None, "b": 1}) == (1, True)
    assert combine_cameras({"a": None, "b": None}) == (None, False)


def test_zone_state_thresholds() -> None:
    z = zone(min_people=2, max_people=4)
    assert zone_state(None, z) == ZoneState.UNKNOWN
    assert zone_state(0, z) == ZoneState.EMPTY
    assert zone_state(1, z) == ZoneState.SHORT
    assert zone_state(2, z) == ZoneState.COVERED
    assert zone_state(4, z) == ZoneState.COVERED
    assert zone_state(5, z) == ZoneState.OVER_LIMIT
    danger = zone(min_people=0, max_people=0)
    assert zone_state(0, danger) == ZoneState.COVERED
    assert zone_state(1, danger) == ZoneState.OVER_LIMIT


def test_zone_counter_unknown_and_partly_seen() -> None:
    clock = FakeClock(START)
    zc = ZoneCounter(zone(cams=("a", "b")), 2.0)
    warm_counter(zc, clock, {"a": [person(0.5, 0.5)], "b": None})
    snap = zc.snapshot(clock.now())
    assert snap.count == 1 and snap.partly_seen and snap.state == ZoneState.COVERED
    zc.observe("a", clock.now(), None)
    snap = zc.snapshot(clock.now())
    assert snap.count is None and snap.state == ZoneState.UNKNOWN


def test_zone_counter_two_cameras_never_add() -> None:
    clock = FakeClock(START)
    zc = ZoneCounter(zone(cams=("a", "b")), 2.0)
    warm_counter(zc, clock, {"a": [person(0.4, 0.5), person(0.6, 0.5)], "b": [person(0.4, 0.5)]})
    assert zc.snapshot(clock.now()).count == 2


def test_one_simulated_hour_is_fast() -> None:
    clock = FakeClock(START)
    zc = ZoneCounter(zone(), 2.0)
    boxes = [person(0.5, 0.5)]
    t0 = time.process_time()  # CPU time of this process, so a busy machine does not fail it
    for _ in range(3600 * 5):
        zc.observe("a", clock.now(), boxes)
        zc.snapshot(clock.now())
        clock.advance(0.2)
    assert time.process_time() - t0 < 1.0


def _feed(zc: ZoneCounter, clock: FakeClock, seconds: float, people: int) -> list[ZoneState]:
    """Feed `seconds` of frames at 5 per second with `people` inside; return the states seen."""
    states = []
    for _ in range(int(seconds * 5)):
        zc.observe("a", clock.now(), [person(0.5, 0.5)] * people)
        states.append(zc.snapshot(clock.now()).state)
        clock.advance(0.2)
    return states


def test_a_short_flicker_does_not_change_a_steady_zone() -> None:
    clock = FakeClock(START)
    zc = ZoneCounter(zone(), 1.0, hold_seconds=4.0)
    assert _feed(zc, clock, 3, 1)[-1] is ZoneState.COVERED
    # Two seconds of missed detections: the median turns Empty, the held state stays Covered.
    assert set(_feed(zc, clock, 2, 0)) == {ZoneState.COVERED}
    assert set(_feed(zc, clock, 3, 1)) == {ZoneState.COVERED}


def test_a_lasting_change_shows_after_the_hold_time() -> None:
    clock = FakeClock(START)
    zc = ZoneCounter(zone(), 1.0, hold_seconds=4.0)
    _feed(zc, clock, 3, 1)
    states = _feed(zc, clock, 8, 0)
    first_empty = states.index(ZoneState.EMPTY)
    assert 4.0 <= first_empty / 5 <= 6.0  # hold plus the smoothing window
    assert states[-1] is ZoneState.EMPTY


def test_cant_see_shows_at_once_whatever_the_hold() -> None:
    clock = FakeClock(START)
    zc = ZoneCounter(zone(), 1.0, hold_seconds=30.0)
    _feed(zc, clock, 3, 1)
    zc.observe("a", clock.now(), None)
    assert zc.snapshot(clock.now()).state is ZoneState.UNKNOWN


def test_hold_zero_keeps_the_old_behaviour() -> None:
    clock = FakeClock(START)
    zc = ZoneCounter(zone(), 1.0, hold_seconds=0.0)
    _feed(zc, clock, 3, 1)
    assert _feed(zc, clock, 2, 0)[-1] is ZoneState.EMPTY


def _body_zone(by: str = "body", overlap: float = 0.3) -> ZoneDef:
    return zone().model_copy(update={"count_by": by, "body_overlap": overlap})


def test_clip_area_cases() -> None:
    from vision.zones.geometry import clip_area

    poly = sq(0.2, 0.2, 0.8, 0.8)
    assert clip_area(poly, Box(x1=0.4, y1=0.4, x2=0.5, y2=0.5)) == pytest.approx(0.01)  # inside
    assert clip_area(poly, Box(x1=0.85, y1=0.1, x2=0.95, y2=0.15)) == 0.0  # outside
    assert clip_area(poly, Box(x1=0.7, y1=0.4, x2=0.9, y2=0.5)) == pytest.approx(0.01)  # half
    notch = [
        Point(x=0.0, y=0.0),
        Point(x=1.0, y=0.0),
        Point(x=1.0, y=1.0),
        Point(x=0.5, y=0.2),
        Point(x=0.0, y=1.0),
    ]
    # box over the notch tip: the box minus the notch triangle (base 0.125, height 0.1)
    assert clip_area(notch, Box(x1=0.4, y1=0.1, x2=0.6, y2=0.3)) == pytest.approx(0.04 - 0.00625)
    assert clip_area(notch, Box(x1=0.4, y1=0.5, x2=0.6, y2=0.7)) == pytest.approx(0.0, abs=1e-9)


def test_body_mode_counts_upper_body_with_feet_outside() -> None:
    low = Box(x1=0.4, y1=0.5, x2=0.5, y2=0.9)  # feet below the zone, 75 percent of the box inside
    assert raw_count([low], zone()) == 0  # feet mode unchanged
    assert raw_count([low], _body_zone()) == 1


def test_body_mode_small_overlap_does_not_count() -> None:
    edge = Box(x1=0.4, y1=0.75, x2=0.5, y2=1.0)  # 20 percent inside
    assert raw_count([edge], _body_zone()) == 0
    assert raw_count([edge], _body_zone(overlap=0.2)) == 1


def test_default_is_feet() -> None:
    z = zone()
    assert z.count_by == "feet" and z.body_overlap == 0.3
