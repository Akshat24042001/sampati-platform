"""Pipeline and clip runner rows with fake source, detector and tracker."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from pathlib import Path

from contracts.vision import Box, Detection
from tools.label_template import make_rows
from tools.run_clip import CLIP_START, full_view_zone, pick_middle_frames, predicted_rows, write_hand_template
from vision.detect.fake import FakeDetector
from vision.health.checker import HealthChecker
from vision.pipeline import FrameResult, Pipeline
from vision.sources.base import Frame
from vision.sources.fake import FakeSource, make_frame
from vision.track.fake import FakeTracker
from vision.zones.counter import ZoneCounter

START = datetime(2026, 1, 1, tzinfo=UTC)
assert START == CLIP_START


def _person(x: float) -> Detection:
    return Detection(box=Box(x1=x, y1=0.4, x2=x + 0.1, y2=0.9), confidence=0.9)


def _frames(seconds: int) -> list[Frame]:
    """Two frames per second with changing content so the health check never sees a frozen picture."""
    out = []
    for i in range(seconds * 2):
        image = make_frame("c", i, START + timedelta(seconds=i * 0.5), value=100 + (i % 2) * 40)
        out.append(image)
    return out


def _run(frames: list[Frame], script: list[list[Detection]]) -> list[FrameResult]:
    zone = full_view_zone("c")
    pipe = Pipeline(
        FakeSource(frames), HealthChecker("c"), FakeDetector(script), FakeTracker(), [ZoneCounter(zone, 1.0)]
    )
    return list(pipe.run())


def test_rows_blank_until_camera_healthy_then_counted() -> None:
    results = _run(_frames(20), [[_person(0.1), _person(0.5)]])
    picked = pick_middle_frames(results, 10, 20)
    rows = predicted_rows(picked, make_rows(20, ["full_view"], 10), 10)
    # The camera turns healthy about 4.5 s in; the 1 s smoothing window is not yet covered at the 5 s
    # middle frame, so block one is blank (Unknown, never a guess), block two is counted.
    assert rows == [["0", "10", "full_view", ""], ["10", "20", "full_view", "2"]]


def test_block_without_a_frame_is_blank() -> None:
    rows = predicted_rows({}, make_rows(20, ["full_view"], 10), 10)
    assert rows == [["0", "10", "full_view", ""], ["10", "20", "full_view", ""]]


def test_unhealthy_frames_leave_zone_count_unknown() -> None:
    frames = [make_frame("c", i, START + timedelta(seconds=i * 0.5), value=100) for i in range(80)]
    results = _run(frames, [[_person(0.1)]])
    rows = predicted_rows(pick_middle_frames(results, 10, 40), make_rows(40, ["full_view"], 10), 10)
    # Block one: smoothing window not yet covered after health turns on. Frozen picture: Unknown, never 0.
    assert [r[3] for r in rows] == ["", "1", "1", ""]
    # Identical frames for 40 s: the frozen check trips, so later frames carry no count.
    assert results[-1].health.healthy is False
    assert results[-1].counts[0].count is None
    assert results[-1].tracks == []


def test_hand_template_written_once_and_never_overwritten(tmp_path: Path) -> None:
    sheet = tmp_path / "hand_count.csv"
    assert write_hand_template(sheet, make_rows(20, ["full_view"], 10)) is True
    sheet.write_text("filled by hand\n", encoding="utf-8")
    assert write_hand_template(sheet, make_rows(20, ["full_view"], 10)) is False
    assert sheet.read_text(encoding="utf-8") == "filled by hand\n"
