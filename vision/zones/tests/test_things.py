"""Vehicles and animals in a zone (use cases, phase 2)."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import numpy as np

from contracts.rules import Compare, RuleDef, Severity
from contracts.vision import Box, Point, Thing, ThingKind, ZoneCount, ZoneDef, ZoneState
from vision.detect.onnx_detector import postprocess_things
from vision.measures import MeasureInput, get_measure
from vision.measures.base import ThingCounts
from vision.zones.things import ThingSet, is_driver, raw_counts

T0 = datetime(2026, 1, 5, tzinfo=UTC)
CORNERS = ((0, 0), (1, 0), (1, 1), (0, 1))
ZONE = ZoneDef(
    zone_id="z",
    name="Gate",
    camera_ids=("c",),
    min_people=0,
    polygon=tuple(Point(x=x, y=y) for x, y in CORNERS),
)
TRUCK = Box(x1=0.2, y1=0.2, x2=0.8, y2=0.8)


def _thing(box: Box, label: str = "truck", kind: ThingKind = "vehicle") -> Thing:
    return Thing(box=box, confidence=0.9, kind=kind, label=label)


def test_one_box_is_one_thing_and_people_are_not_things() -> None:
    logits = np.full((3, 91), -10.0, dtype=np.float32)
    logits[0, 8], logits[0, 3] = 3.0, 2.0  # truck, also looks a bit like a car
    logits[1, 18] = 3.0  # dog
    logits[2, 1] = 3.0  # person
    boxes = np.tile(np.array([0.5, 0.5, 0.2, 0.2], dtype=np.float32), (3, 1))
    found = postprocess_things(boxes, logits, 0.5, 0.03)
    assert sorted((t.kind, t.label) for t in found) == [("animal", "dog"), ("vehicle", "truck")]


def test_driver_in_the_cab_is_not_on_foot_but_a_person_in_front_is() -> None:
    driver = Box(x1=0.3, y1=0.25, x2=0.4, y2=0.45)
    in_front = Box(x1=0.4, y1=0.4, x2=0.5, y2=0.85)
    beside_feet_low = Box(x1=0.6, y1=0.5, x2=0.7, y2=0.78)
    assert is_driver(driver, TRUCK)
    assert not is_driver(in_front, TRUCK) and not is_driver(beside_feet_low, TRUCK)
    assert raw_counts([driver, in_front], [_thing(TRUCK)], ZONE) == (1, 0, 1)


def test_no_danger_without_a_car_bus_or_truck() -> None:
    person = Box(x1=0.4, y1=0.4, x2=0.5, y2=0.9)
    assert raw_counts([person], [], ZONE) == (0, 0, 0)
    assert raw_counts([person], [_thing(TRUCK, "motorcycle")], ZONE) == (1, 0, 0)


def test_counts_are_smoothed_and_unknown_when_the_camera_cannot_see() -> None:
    things = ThingSet([ZONE], {"z": 3.0})
    assert things.counts(T0) == {}  # not watched long enough: unknown, never 0
    for second in range(6):
        seen = [] if second == 4 else [_thing(TRUCK)]  # one missed picture changes nothing
        things.observe(T0 + timedelta(seconds=second), [], seen)
    assert things.counts(T0 + timedelta(seconds=5)) == {"z": ThingCounts(1, 0, 0)}
    things.reset()
    assert things.counts(T0 + timedelta(seconds=5)) == {}


def test_measures_read_their_own_number() -> None:
    rule = RuleDef(
        rule_id="r",
        version=1,
        name="n",
        measure="people_near_vehicle",
        zone_ids=("z",),
        compare=Compare.GT,
        value=0,
        for_seconds=0,
        severity=Severity.HIGH,
    )
    seen = ZoneCount(zone_id="z", ts=T0, count=1, state=ZoneState.COVERED)
    inp = MeasureInput(ts=T0, zone_counts={"z": seen}, thing_counts={"z": ThingCounts(2, 0, 1)})
    assert get_measure("people_near_vehicle").value(rule, "z", inp) == 1.0
    assert get_measure("vehicles_in_zone").value(rule, "z", inp) == 2.0
    assert (
        get_measure("animals_in_zone").value(rule, "z", MeasureInput(ts=T0, zone_counts={"z": seen})) is None
    )
