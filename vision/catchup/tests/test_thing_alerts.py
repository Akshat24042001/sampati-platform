"""From a vehicle in the picture to an alert, through the real camera runner (use cases, phase 2)."""

from __future__ import annotations

import asyncio
from datetime import timedelta
from pathlib import Path

import numpy as np
from numpy.typing import NDArray

from contracts.vision import Box, Detection, Thing
from vision.catchup.tests.fakes import CAMERA, T0, MarkDetector, _frame, make_runner, rule


class TruckDetector(MarkDetector):
    """Always a truck; a person on foot beside it when the picture is marked."""

    def __init__(self) -> None:
        self.asked = 0

    def detect_things(self, image: NDArray[np.uint8]) -> tuple[list[Detection], list[Thing]]:
        self.asked += 1
        truck = Box(x1=0.1, y1=0.2, x2=0.9, y2=0.8)
        return self.detect(image), [Thing(box=truck, confidence=0.9, kind="vehicle", label="truck")]


def _play(measure: str, person: bool, detector: TruckDetector, media: Path) -> list[dict[str, object]]:
    runner, store = make_runner([rule("gt", 0, 3, measure=measure)], media)
    runner._detector = detector
    runner._pipeline._detector = detector

    async def go() -> None:
        for i in range(60):
            await runner.process(_frame(CAMERA, i, T0 + timedelta(seconds=i * 0.5), person, i % 2))

    asyncio.run(go())
    return [found.row for found in store._found]


def test_vehicle_and_person_near_vehicle_open_alerts(tmp_path: Path) -> None:
    assert len(_play("vehicles_in_zone", False, TruckDetector(), tmp_path)) == 1
    assert len(_play("people_near_vehicle", True, TruckDetector(), tmp_path)) == 1
    assert _play("people_near_vehicle", False, TruckDetector(), tmp_path) == []


def test_vehicles_are_only_looked_for_when_a_rule_asks(tmp_path: Path) -> None:
    detector = TruckDetector()
    _play("people_in_zone", True, detector, tmp_path)
    assert detector.asked == 0
