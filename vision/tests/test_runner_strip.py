"""A camera runner saves the picture strip with the incident and reports the condition end (A-10, A-11)."""

from __future__ import annotations

import asyncio
import itertools
import uuid
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any, cast

import numpy as np

from contracts.rules import Compare, RuleDef, Severity
from contracts.vision import Box, Detection, FrameMeta, Point, ZoneDef
from vision.camera_runner import CameraRunner
from vision.detect.fake import FakeDetector
from vision.setup_reader import CameraSetup
from vision.sources.base import Frame
from vision.store import Store
from vision.strip import StripConfig, StripPicture

T0 = datetime(2026, 12, 23, 14, 2, 10, tzinfo=UTC)
SQUARE = (Point(x=0, y=0), Point(x=1, y=0), Point(x=1, y=1), Point(x=0, y=1))
WAIT = 20
EMPTY_FRAMES = 80


class StripStore:
    def __init__(self) -> None:
        self.strips: list[list[StripPicture]] = []
        self.ends: list[tuple[str, str, datetime, str]] = []

    async def create_incident(
        self, row: dict[str, Any], snapshot: str | None = None, strip: Any = ()
    ) -> uuid.UUID | None:
        self.strips.append(list(strip))
        return uuid.uuid4()

    async def condition_end(self, rule_key: str, subject: str, ended_at: datetime, reason: str) -> None:
        self.ends.append((rule_key, subject, ended_at, reason))

    async def open_incidents(self) -> set[tuple[str, str]]:
        return set()

    async def camera_health(self, *args: Any) -> bool:
        return False

    async def zone_state(self, *args: Any) -> bool:
        return False

    async def nothing(self, *args: Any) -> None:
        return None

    zone_sample = resolve_open = add_repeat = watermark = foot_points = nothing


def test_strip_and_end_reach_the_store(tmp_path: Path) -> None:
    cam = CameraSetup(
        camera_id=uuid.uuid4(), name="Cam", source_kind="file", file_path=None, created_at=T0,
        checks_per_second=2.0, model="nano", head_blur=True, strip=StripConfig(frames=3, max_width=320),
    )  # fmt: skip
    zone = ZoneDef(
        zone_id=str(uuid.uuid4()), name="Z", polygon=SQUARE, camera_ids=(str(cam.camera_id),), min_people=1
    )
    rule = RuleDef.model_validate(
        {
            "rule_id": str(uuid.uuid4()), "version": 1, "name": "Empty", "measure": "people_in_zone",
            "zone_ids": (zone.zone_id,), "compare": Compare.LT, "value": 1, "for_seconds": WAIT,
            "severity": Severity.HIGH, "cooldown_seconds": 0, "clear_after_seconds": 0, "actions": [],
        }
    )  # fmt: skip
    person = Detection(box=Box(x1=0.4, y1=0.3, x2=0.6, y2=0.9), confidence=0.9)
    store = StripStore()
    script: list[list[Detection]] = [[] for _ in range(EMPTY_FRAMES)] + [[person]]
    runner = CameraRunner(
        cam, uuid.uuid4(), [zone], {zone.zone_id: 3.0}, [rule], cast(Store, store), tmp_path,
        FakeDetector(script),
    )  # fmt: skip
    rng = np.random.default_rng(1)

    async def play() -> None:
        await runner.start()
        for i in range(EMPTY_FRAMES + 20):
            image = rng.integers(0, 255, (180, 320, 3), dtype=np.uint8)
            meta = FrameMeta(
                camera_id=str(cam.camera_id), index=i, ts=T0 + timedelta(seconds=i / 2), width=320, height=180
            )
            await runner.process(Frame(meta=meta, image=image))

    asyncio.run(play())
    (strip,) = store.strips
    assert [p.position for p in strip] == [0, 1, 2]
    gaps = [(b.taken_at - a.taken_at).total_seconds() for a, b in itertools.pairwise(strip)]
    assert all(abs(g - WAIT / 2) <= 1 for g in gaps)
    assert all((tmp_path / p.path).is_file() for p in strip)
    (end,) = store.ends
    assert end[3] == "cleared" and end[2] > strip[-1].taken_at
