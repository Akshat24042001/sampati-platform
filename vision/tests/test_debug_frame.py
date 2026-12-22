"""Detection view frame: heads blurred in the written file, boxes and zones drawn, atomic write."""

from __future__ import annotations

import asyncio
from datetime import UTC, datetime
from pathlib import Path

import cv2
import numpy as np

from contracts.vision import Box, Point, Track, ZoneCount, ZoneDef, ZoneState
from vision.debug_frame import DetectionWriter, render, write_jpeg

NOW = datetime(2026, 12, 20, 10, 2, tzinfo=UTC)
BOX = Box(x1=0.25, y1=0.2, x2=0.5, y2=0.9)


def _source() -> np.ndarray:
    return np.random.default_rng(3).integers(0, 256, size=(200, 400, 3), dtype=np.uint8)


def _zone() -> ZoneDef:
    poly = (Point(x=0.6, y=0.1), Point(x=0.95, y=0.1), Point(x=0.95, y=0.9), Point(x=0.6, y=0.9))
    return ZoneDef(zone_id="z1", name="Office floor", polygon=poly, camera_ids=("c1",), min_people=1)


def _track() -> Track:
    return Track(track_id=1, box=BOX, confidence=0.9)


def _count(state: ZoneState, n: int | None) -> ZoneCount:
    return ZoneCount(zone_id="z1", ts=NOW, count=n, state=state)


def test_head_pixels_differ_from_the_source_and_the_bar_is_drawn() -> None:
    image = _source()
    out = render(image, [_track()], [_zone()], [_count(ZoneState.COVERED, 1)], "Gate", NOW, max_width=400)
    assert out.shape == image.shape
    # inside the head area, away from the box outline and the top bar
    head = (slice(45, 52), slice(110, 150))
    assert not np.array_equal(out[head], image[head])
    assert len({tuple(p) for p in out[head].reshape(-1, 3)}) <= 16
    assert not np.array_equal(out[:20], image[:20])  # the top bar


def test_blur_can_be_switched_off_and_wide_frames_shrink() -> None:
    image = _source()
    out = render(image, [_track()], [], [], "Gate", NOW, max_width=200, blur=False)
    assert out.shape == (100, 200, 3)


def test_written_file_has_a_blurred_head(tmp_path: Path) -> None:
    image = _source()
    path = tmp_path / "d" / "c1.jpg"
    writer = DetectionWriter(path, "Gate", 90, 400)
    writer.write(image, [_track()], [_zone()], [_count(ZoneState.EMPTY, 0)], NOW)
    bgr = cv2.imdecode(np.fromfile(path, dtype=np.uint8), cv2.IMREAD_COLOR)
    assert bgr is not None
    decoded = cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB)
    head = (slice(45, 52), slice(110, 150))
    assert decoded.shape == image.shape
    assert not np.array_equal(decoded[head], image[head])
    # Blocks are flat: the head area is far smoother than the noisy source.
    assert decoded[head].astype(float).std() < image[head].astype(float).std() / 2
    assert not list(path.parent.glob("*.tmp"))


def test_write_replaces_the_old_file(tmp_path: Path) -> None:
    path = tmp_path / "c1.jpg"
    write_jpeg(_source(), path, 70)
    first = path.read_bytes()
    write_jpeg(np.zeros((50, 50, 3), dtype=np.uint8), path, 70)
    assert path.read_bytes() != first


def test_submit_skips_while_the_last_write_runs(tmp_path: Path) -> None:
    async def scenario() -> None:
        writer = DetectionWriter(tmp_path / "c1.jpg", "Gate", 70, 400)
        assert writer.submit(_source(), [], [], [], NOW) is True
        assert writer.submit(_source(), [], [], [], NOW) is False
        while writer.busy:
            await asyncio.sleep(0.01)
        assert writer.submit(_source(), [], [], [], NOW) is True
        while writer.busy:
            await asyncio.sleep(0.01)

    asyncio.run(scenario())
    assert (tmp_path / "c1.jpg").stat().st_size > 0


def test_a_restricted_zone_reads_clear_or_someone_inside() -> None:
    from vision.debug_frame import _label

    zone = _zone().model_copy(update={"min_people": 0, "max_people": 0})
    assert _label(zone, _count(ZoneState.COVERED, 0)) == "Office floor: Clear"
    assert _label(zone, _count(ZoneState.OVER_LIMIT, 2)) == "Office floor: Someone inside"
    assert _label(_zone(), _count(ZoneState.COVERED, 1)) == "Office floor: 1 person, Covered"


def test_a_person_missing_kit_gets_an_orange_box_and_label() -> None:
    image = _source()
    plain = render(image, [_track()], [_zone()], [], "Gate", NOW, max_width=400)
    kit = render(image, [_track()], [_zone()], [], "Gate", NOW, max_width=400, kit={1: ["Helmet"]})
    x2, y2 = round(BOX.x2 * 400), round(BOX.y2 * 200)
    assert tuple(plain[y2 - 1, x2 - 20]) == (255, 255, 255)
    assert tuple(kit[y2 - 1, x2 - 20]) == (240, 120, 20)
    other = render(image, [_track()], [_zone()], [], "Gate", NOW, max_width=400, kit={2: ["Helmet"]})
    assert np.array_equal(plain, other)
