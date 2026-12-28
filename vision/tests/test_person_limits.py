""" "How sure" and "smallest person" reach each camera, without a restart (D59)."""

from __future__ import annotations

import asyncio
import uuid
from datetime import UTC, datetime, timedelta
from pathlib import Path
from types import SimpleNamespace
from typing import cast
from unittest.mock import AsyncMock

import cv2
import numpy as np
from numpy.typing import NDArray

from contracts.rules import Compare, Firing, Severity
from contracts.vision import Box, CameraHealth, Detection, FrameMeta, HealthReason, Thing
from vision.blur import blur_heads
from vision.camera_runner import CameraRunner
from vision.detect.fake import FakeDetector
from vision.detect.person_filter import PersonFilter, PersonLimits, look
from vision.health.checker import HealthChecker
from vision.pipeline import FrameResult, Pipeline
from vision.service import apply_setup
from vision.setup_reader import SettingRow, Setup, build_setup
from vision.sources.base import Frame
from vision.sources.fake import make_frame
from vision.store import Store
from vision.tests.test_live_loop import RecordingStore
from vision.track.fake import FakeTracker

T0 = datetime(2026, 12, 25, 9, 0, tzinfo=UTC)
IMAGE = np.zeros((36, 64, 3), dtype=np.uint8)


def _person(confidence: float, height: float) -> Detection:
    return Detection(box=Box(x1=0.1, y1=0.1, x2=0.2, y2=0.1 + height), confidence=confidence)


SURE = _person(0.9, 0.5)
UNSURE = _person(0.3, 0.5)
SMALL = _person(0.9, 0.02)
TRUCK = Thing(box=Box(x1=0.1, y1=0.2, x2=0.9, y2=0.8), confidence=0.6, kind="vehicle", label="truck")


def _camera_row(camera_id: uuid.UUID) -> SimpleNamespace:
    return SimpleNamespace(
        id=camera_id, name="Cam", source_kind="rtsp", file_path=None, created_at=T0, host=None, sub_path=None
    )


def _setup(cameras: list[uuid.UUID], rows: list[SettingRow]) -> Setup:
    return build_setup(uuid.uuid4(), 1, [_camera_row(c) for c in cameras], [], [], rows, [])


def _runner(setup: Setup, at: int, shared: FakeDetector | PersonFilter, media: Path) -> CameraRunner:
    store = cast(Store, RecordingStore())
    return CameraRunner(setup.cameras[at], setup.site_id, [], {}, [], store, media, shared)


def _camera_firing(camera: uuid.UUID) -> Firing:
    return Firing(
        rule_id=str(uuid.uuid4()), rule_version=1, subject_id=str(camera), measure="camera_health",
        value=0, compare=Compare.LT, threshold=1, condition_since=T0, fired_at=T0, severity=Severity.HIGH,
    )  # fmt: skip


def test_unset_values_are_the_ones_the_settings_screen_states() -> None:
    limits = _setup([uuid.uuid4()], []).cameras[0].people
    assert limits == PersonLimits(min_confidence=0.40, min_height=0.04)
    assert limits.keep([_person(0.39, 0.5), _person(0.41, 0.5), _person(0.9, 0.03)]) == [_person(0.41, 0.5)]


def test_camera_value_wins_over_site_value() -> None:
    near, far = uuid.uuid4(), uuid.uuid4()
    rows = [
        SettingRow("detect.min_confidence", "site", None, 0.6),
        SettingRow("detect.min_confidence", "camera", far, 0.2),
        SettingRow("detect.min_person_height", "camera", far, 0.01),
    ]
    first, second = _setup([near, far], rows).cameras
    assert first.people == PersonLimits(0.6, 0.04)
    assert second.people == PersonLimits(0.2, 0.01)


def test_cameras_sharing_one_model_keep_their_own_limits(tmp_path: Path) -> None:
    near, far = uuid.uuid4(), uuid.uuid4()
    rows = [
        SettingRow("detect.min_confidence", "camera", far, 0.2),
        SettingRow("detect.min_person_height", "camera", far, 0.01),
    ]
    setup = _setup([near, far], rows)
    shared = FakeDetector([[SURE, UNSURE, SMALL]], things=[TRUCK])
    strict, loose = (_runner(setup, at, shared, tmp_path) for at in (0, 1))
    assert strict.detector.detect(IMAGE) == [SURE]
    assert loose.detector.detect(IMAGE) == [SURE, UNSURE, SMALL]
    assert strict.detector.detect_things(IMAGE) == ([SURE], [TRUCK])


def test_changed_settings_apply_without_a_restart(tmp_path: Path) -> None:
    camera = uuid.uuid4()
    runner = _runner(_setup([camera], []), 0, FakeDetector([[SURE, UNSURE, SMALL]]), tmp_path)
    detector = runner.detector
    rows = [SettingRow("detect.min_confidence", "site", None, 0.25)]
    apply_setup(_setup([camera], rows), [runner])
    assert runner.detector is detector  # the pipeline and catch-up hold this same object
    assert detector.detect(IMAGE) == [SURE, UNSURE]
    apply_setup(_setup([camera], []), [runner])
    assert detector.detect(IMAGE) == [SURE]


def test_borrowed_detector_is_not_filtered_twice(tmp_path: Path) -> None:
    camera = uuid.uuid4()
    shared = FakeDetector([[SURE, UNSURE]])
    live = _runner(
        _setup([camera], [SettingRow("detect.min_confidence", "site", None, 0.5)]), 0, shared, tmp_path
    )
    rows = [SettingRow("detect.min_confidence", "site", None, 0.2)]
    late = _runner(_setup([camera], rows), 0, cast(PersonFilter, live.detector), tmp_path)
    assert late.detector.detect(IMAGE) == [SURE, UNSURE]


def test_raised_limits_still_blur_the_people_left_out() -> None:
    faint = _person(0.2, 0.5)
    shared = FakeDetector([[SURE, _person(0.45, 0.5), SMALL, faint]])
    strict = PersonFilter(shared, PersonLimits(min_confidence=0.8, min_height=0.3))
    seen = look(strict, IMAGE)
    assert seen.people == [SURE]
    assert seen.heads == [SURE.box, _person(0.45, 0.5).box, SMALL.box, faint.box]
    strict.limits = PersonLimits(min_confidence=0.95, min_height=0.5)
    assert look(strict, IMAGE).heads == seen.heads  # raising a setting never blurs less


def test_alert_picture_blurs_a_person_below_the_limits(tmp_path: Path) -> None:
    camera = uuid.uuid4()
    rows = [SettingRow("detect.min_confidence", "site", None, 0.95)]
    runner = _runner(_setup([camera], rows), 0, FakeDetector([[SURE]]), tmp_path)
    noise = np.random.default_rng(1).integers(0, 255, (360, 640, 3), dtype=np.uint8)
    runner.still = lambda _: Frame(
        FrameMeta(camera_id=str(camera), index=0, ts=T0, width=640, height=360), noise
    )
    firing = cast(Firing, SimpleNamespace(fired_at=T0))
    rel = asyncio.run(runner._save_still(uuid.uuid4(), firing))
    assert rel is not None
    saved = cv2.imread(str(tmp_path / rel))
    assert saved is not None
    head = saved[40:75, 66:126]  # inside SURE's head, which is not counted here
    assert head.std() < noise[40:75, 66:126].std() / 2


def test_camera_fault_picture_is_blurred_and_the_switch_is_live(tmp_path: Path) -> None:
    camera = uuid.uuid4()
    runner = _runner(_setup([camera], []), 0, FakeDetector([[SURE]]), tmp_path)
    noise = np.random.default_rng(1).integers(0, 255, (360, 640, 3), dtype=np.uint8)
    frame = Frame(FrameMeta(camera_id=str(camera), index=0, ts=T0, width=640, height=360), noise)
    fault = CameraHealth(camera_id=str(camera), ts=T0, reason=HealthReason.DARK)
    res = FrameResult(frame=frame, health=fault, tracks=[], counts=[])
    saved: list[float] = []

    async def keep(
        incident_id: uuid.UUID, firing: Firing, image: NDArray[np.uint8], boxes: list[Box]
    ) -> None:
        out = blur_heads(image, boxes) if runner.camera.head_blur else image
        saved.append(float(out[40:75, 66:126].std()))

    runner._save_snapshot = keep  # type: ignore[method-assign,assignment]
    store = AsyncMock()
    store.create_incident.return_value = None
    runner._store = store
    asyncio.run(runner._fire(_camera_firing(camera), res, {}, fault))
    apply_setup(_setup([camera], [SettingRow("privacy.head_blur", "camera", camera, False)]), [runner])
    asyncio.run(runner._fire(_camera_firing(camera), res, {}, fault))
    clear = float(noise[40:75, 66:126].std())
    assert saved[0] < clear / 2
    assert saved[1] == clear
    assert not look(runner.detector, noise).blur


def _pipeline_results(found: list[Detection]) -> list[FrameResult]:
    detector = PersonFilter(FakeDetector([found]), PersonLimits())
    pipe = Pipeline(None, HealthChecker("c"), detector, FakeTracker(), [])
    return [
        pipe.step(make_frame("c", i, T0 + timedelta(seconds=i * 0.5), value=100 + (i % 2) * 40))
        for i in range(20)
    ]


def test_faint_person_is_blurred_but_never_counted_or_tracked() -> None:
    faint = _person(0.12, 0.5)
    last = _pipeline_results([faint])[-1]
    assert last.health.healthy
    assert last.tracks == []
    assert last.heads == [faint.box]


def test_frames_of_a_camera_that_cannot_see_still_say_where_heads_are() -> None:
    """The Detection view shows these frames too."""
    first = _pipeline_results([SURE])[0]
    assert not first.health.healthy
    assert first.tracks == []
    assert first.heads == [SURE.box]
