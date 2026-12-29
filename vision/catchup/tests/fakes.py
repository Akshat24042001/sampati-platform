"""Saved video made up from a script, a detector that reads the script, and a ready runner."""

from __future__ import annotations

import uuid
from collections.abc import Iterator, Sequence
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any, cast

import numpy as np
from numpy.typing import NDArray

from contracts.rules import RuleDef
from contracts.vision import Box, Detection, FrameMeta, Point, Thing, ZoneDef
from vision.camera_runner import CameraRunner
from vision.catchup.plan import Span
from vision.catchup.store import CatchupStore
from vision.setup_reader import CameraSetup
from vision.sources.base import Frame

T0 = datetime(2026, 12, 23, 20, 0, tzinfo=UTC)
CAMERA, SITE, ZONE = uuid.uuid4(), uuid.uuid4(), uuid.uuid4()
SQUARE = (Point(x=0, y=0), Point(x=1, y=0), Point(x=1, y=1), Point(x=0, y=1))
KEY_EVERY = 4.0
PIECE = 60.0
CLOSE_RATE = 2.0
# Furniture-like blocks: a view to recognise, as every real camera has (D65). 36 by 64, three colours.
ROOM = np.random.default_rng(3).integers(40, 200, (9, 16, 1)).repeat(4, 0).repeat(4, 1).repeat(3, 2)


def at(seconds: float) -> datetime:
    return T0 + timedelta(seconds=seconds)


class ScriptVideo:
    """People stand in view during `people` (start, end in seconds); video exists during `recorded`."""

    name = "script"
    waited = 0.0

    def __init__(
        self, recorded: Sequence[tuple[float, float]], people: Sequence[tuple[float, float]] = ()
    ) -> None:
        self._recorded = recorded
        self._people = people
        self.close_seconds = 0.0
        self.prepared: list[Span] = []

    def spans(self, camera_id: uuid.UUID, start: datetime, end: datetime) -> list[Span]:
        out: list[Span] = []
        for first, last in self._recorded:
            here = first
            while here < last:
                stop = min(here + PIECE, last)
                out.append(Span(at(here), at(stop)))
                here = stop
        return [s for s in out if s.end > start and s.start < end]

    def prepare(self, camera_id: uuid.UUID, span: Span) -> None:
        self.prepared.append(span)

    def frames(self, camera_id: uuid.UUID, span: Span, rate: float | None) -> Iterator[Frame]:
        step = KEY_EVERY if rate is None else 1.0 / rate
        first = (span.start - T0).total_seconds()
        if rate is not None:
            self.close_seconds += (span.end - span.start).total_seconds()
        n = -(-first // step)
        index = 0
        while (seconds := n * step) < (span.end - T0).total_seconds():
            if any(a <= seconds < b for a, b in self._recorded):
                there = any(a <= seconds < b for a, b in self._people)
                yield _frame(camera_id, index, at(seconds), there, int(n) % 2)
                index += 1
            n += 1


def _frame(camera_id: uuid.UUID, index: int, ts: datetime, person: bool, odd: int) -> Frame:
    # The background changes a little each frame so the picture never counts as frozen.
    image = (ROOM + odd * 40).astype(np.uint8)
    image[0, 0, 0] = 255 if person else 0
    return Frame(FrameMeta(camera_id=str(camera_id), index=index, ts=ts, width=64, height=36), image)


class MarkDetector:
    """Sees one person when the corner mark of the picture is set."""

    provider = "Fake"

    def detect(self, image: NDArray[np.uint8]) -> list[Detection]:
        if image[0, 0, 0] != 255:
            return []
        return [Detection(box=Box(x1=0.4, y1=0.2, x2=0.6, y2=0.8), confidence=0.9)]

    def detect_things(self, image: NDArray[np.uint8]) -> tuple[list[Detection], list[Thing]]:
        return self.detect(image), []


def rule(compare: str, value: float, wait: float, **more: Any) -> RuleDef:
    body = {
        "rule_id": str(uuid.uuid4()), "version": 1, "name": "Rule", "measure": "people_in_zone",
        "zone_ids": [str(ZONE)], "camera_ids": [], "compare": compare, "value": value,
        "for_seconds": wait, "schedule": "always", "severity": "medium", "cooldown_seconds": 0,
        "clear_after_seconds": 5, "actions": [], **more,
    }  # fmt: skip
    return RuleDef.model_validate(body)


def make_runner(rules: Sequence[RuleDef], media: Path) -> tuple[CameraRunner, CatchupStore]:
    camera = CameraSetup(
        camera_id=CAMERA, name="Cam", source_kind="rtsp", file_path=None, created_at=T0,
        checks_per_second=CLOSE_RATE, model="nano", head_blur=False,
    )  # fmt: skip
    zone = ZoneDef(
        zone_id=str(ZONE), name="Area", polygon=SQUARE, camera_ids=(str(CAMERA),), min_people=1,
        max_people=None,
    )  # fmt: skip
    store = CatchupStore(cast(Any, None), SITE, CAMERA, media)
    runner = CameraRunner(
        camera, SITE, [zone], {zone.zone_id: 3.0}, rules, store, media, MarkDetector(), site_timezone="UTC"
    )
    return runner, store
