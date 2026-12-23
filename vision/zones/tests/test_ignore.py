"""Ignore areas (D47, D51): people in an Ignore area are never counted or stored."""

from __future__ import annotations

import asyncio
import uuid
from datetime import UTC, datetime, timedelta
from pathlib import Path
from types import SimpleNamespace
from typing import Any, cast

from contracts.vision import Box, Detection, Point, Track, ZoneDef, read_kind
from vision.camera_runner import CameraRunner
from vision.detect.fake import FakeDetector
from vision.setup_reader import CameraSetup, SettingRow, build_setup
from vision.sources.fake import make_frame
from vision.store import Store
from vision.tests.test_live_loop import RecordingStore
from vision.zones.counter import drop_ignored_tracks, split_ignored

T0 = datetime(2026, 12, 22, 9, 0, tzinfo=UTC)
WHOLE = (Point(x=0, y=0), Point(x=1, y=0), Point(x=1, y=1), Point(x=0, y=1))
LEFT = (Point(x=0, y=0), Point(x=0.5, y=0), Point(x=0.5, y=1), Point(x=0, y=1))
GREY = 128
FRAMES = 24  # past one save time (10 s), so foot dots are written
STEP = timedelta(seconds=0.5)


def _cam() -> CameraSetup:
    return CameraSetup(
        camera_id=uuid.uuid4(), name="Cam", source_kind="rtsp", file_path=None, created_at=T0,
        checks_per_second=2.0, model="nano", head_blur=True,
    )  # fmt: skip


def _zone(cam: str, polygon: tuple[Point, ...], kind: str, **over: Any) -> ZoneDef:
    return ZoneDef.model_validate(
        {"zone_id": str(uuid.uuid4()), "name": kind, "polygon": polygon, "camera_ids": (cam,),
         "min_people": 0, "kind": kind, **over}
    )  # fmt: skip


class _Samples(RecordingStore):
    def __init__(self) -> None:
        super().__init__()
        self.samples: list[int | None] = []
        self.feet: list[list[tuple[float, float]]] = []

    async def zone_sample(self, zone_key: uuid.UUID, ts: datetime, count: int | None, state: str) -> None:
        self.samples.append(count)

    async def foot_points(self, camera_id: uuid.UUID, ts: datetime, feet: Any, keep: int) -> None:
        self.feet.append(list(feet))


def test_only_ignore_stays_ignore_and_every_other_stored_value_is_a_watched_area() -> None:
    assert read_kind("ignore") == "ignore"
    for old in ("watch", "restricted", "staffed", "keep_clear", "no_lone", "capacity", "danger", None):
        assert read_kind(old) == "watch"


def test_ignore_areas_drop_people_by_their_own_counting() -> None:
    feet_area = _zone("c", LEFT, "ignore")
    body_area = _zone("c", LEFT, "ignore", count_by="body", body_overlap=0.4)
    watch = _zone("c", WHOLE, "watch")
    counted, ignore = split_ignored([watch, feet_area])
    assert counted == [watch] and ignore == [feet_area]
    # Feet just right of the line, almost half the body on the left.
    straddle = Track(track_id=1, box=Box(x1=0.05, y1=0.2, x2=1.0, y2=0.9), confidence=0.9)
    assert drop_ignored_tracks([straddle], [feet_area]) == [straddle]
    assert drop_ignored_tracks([straddle], [body_area]) == []


def test_a_person_in_an_ignore_area_is_not_counted_in_an_overlapping_zone_nor_stored_as_a_dot() -> None:
    cam = _cam()
    cam_id = str(cam.camera_id)
    watch, ignore = _zone(cam_id, WHOLE, "watch"), _zone(cam_id, LEFT, "ignore")
    inside = Detection(box=Box(x1=0.1, y1=0.3, x2=0.3, y2=0.9), confidence=0.9)
    outside = Detection(box=Box(x1=0.7, y1=0.3, x2=0.9, y2=0.9), confidence=0.9)
    store = _Samples()
    runner = CameraRunner(
        cam, uuid.uuid4(), [watch, ignore], {watch.zone_id: 1.0, ignore.zone_id: 1.0}, [],
        cast(Store, store), Path("."), FakeDetector([[inside, outside]]),
    )  # fmt: skip
    assert [z.zone_id for z in runner.zones] == [watch.zone_id]

    async def play() -> None:
        for i in range(FRAMES):
            await runner.process(make_frame(cam_id, i, T0 + STEP * i, value=GREY))

    asyncio.run(play())
    known = [c for c in store.samples if c is not None]
    assert known and set(known) == {1}
    dots = [p for batch in store.feet for p in batch]
    assert dots and all(x > 0.5 for x, _ in dots)


def test_the_setup_reader_takes_ignore_from_the_zone_setting_and_no_limits_from_the_row() -> None:
    cam_id, key, zone_row_id = uuid.uuid4(), uuid.uuid4(), uuid.uuid4()
    cam = SimpleNamespace(id=cam_id, name="C", source_kind="rtsp", file_path=None, created_at=T0)
    polygon = [{"x": p.x, "y": p.y} for p in LEFT]
    row = SimpleNamespace(
        id=zone_row_id, zone_key=key, name="Road", polygon=polygon, min_people=2, max_people=5
    )
    link = SimpleNamespace(zone_id=zone_row_id, camera_id=cam_id)
    settings = [SettingRow("zone.type", "zone", key, "ignore")]
    setup = build_setup(uuid.uuid4(), 1, [cam], [row], [link], settings, [])
    assert setup.zones[0].kind == "ignore"
    plain = build_setup(uuid.uuid4(), 1, [cam], [row], [link], [], [])
    assert plain.zones[0].kind == "watch"
    # Limits saved on the row before D51 are not used: with no rule the area has none.
    assert (plain.zones[0].min_people, plain.zones[0].max_people) == (0, None)
