"""Training pictures in vision (D48): collection windows, cut-outs from fake frames, accuracy maths."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta
from pathlib import Path

import cv2
import numpy as np
import pytest

from contracts.training import Rect
from contracts.vision import Box, Point, Track, ZoneDef
from vision.ppe.detector import INPUT_SIZE
from vision.ppe.items import BodyArea, PpeItem
from vision.ppe.prompt import ItemHit
from vision.training.accuracy import ItemPairs, best_of, levels, score_at, summarize
from vision.training.check import best_scores
from vision.training.collector import Collector
from vision.training.cutout import as_crop, cut_out
from vision.training.window import Collection, is_due, is_open, room_left

T0 = datetime(2026, 12, 22, 9, 0, tzinfo=UTC)
CAMERA = uuid.uuid4()
ZONE = str(uuid.uuid4())


def _collection(every: int = 30, most: int = 10, start: datetime = T0, hours: float = 1) -> Collection:
    return Collection(uuid.uuid4(), CAMERA, start, start + timedelta(hours=hours), every, most)


def _track(n: int, x1: float, y1: float, x2: float, y2: float) -> Track:
    return Track(track_id=n, box=Box(x1=x1, y1=y1, x2=x2, y2=y2), confidence=0.9)


def _zone() -> ZoneDef:
    corners = ((0.0, 0.0), (0.5, 0.0), (0.5, 1.0), (0.0, 1.0))
    polygon = tuple(Point(x=x, y=y) for x, y in corners)
    return ZoneDef(zone_id=ZONE, name="Bench", camera_ids=(str(CAMERA),), polygon=polygon, min_people=0)


def test_collection_window_and_due() -> None:
    col = _collection()
    assert not is_open(col, T0 - timedelta(seconds=1))
    assert is_open(col, T0)
    assert not is_open(col, T0 + timedelta(hours=1))
    assert is_due(None, T0, 30)
    assert not is_due(T0, T0 + timedelta(seconds=29), 30)
    assert is_due(T0, T0 + timedelta(seconds=30), 30)
    assert room_left(col, 4) == 6 and room_left(col, 12) == 0


def test_collector_saves_cut_outs_every_n_seconds_up_to_the_most(tmp_path: Path) -> None:
    clock = [T0 + timedelta(minutes=1)]
    collector = Collector(tmp_path, now=lambda: clock[0])
    col = _collection(every=30, most=3)
    collector.update([col], {}, max_people=2)
    image = np.zeros((100, 200, 3), dtype=np.uint8)
    tracks = [_track(1, 0.1, 0.2, 0.2, 0.9), _track(2, 0.6, 0.1, 0.9, 0.95), _track(3, 0.4, 0.4, 0.45, 0.5)]
    try:
        assert collector.observe(CAMERA, clock[0], image, tracks, [_zone()]) == 2
        assert collector.observe(CAMERA, clock[0], image, tracks, [_zone()]) == 0  # not due yet
        clock[0] += timedelta(seconds=30)
        assert collector.observe(CAMERA, clock[0], image, tracks, [_zone()]) == 1  # one left of 3
        clock[0] += timedelta(seconds=30)
        assert collector.observe(CAMERA, clock[0], image, tracks, [_zone()]) == 0  # full
        assert collector.observe(uuid.uuid4(), clock[0], image, tracks, []) == 0  # other camera
        collector.wait_idle()
        rows = collector.drain()
    finally:
        collector.close()
    assert len(rows) == 3
    biggest = rows[0]
    assert biggest.box.frame == Rect(x1=0.6, y1=0.1, x2=0.9, y2=0.95)
    assert biggest.zone_key is None
    assert rows[1].zone_key == uuid.UUID(ZONE)
    for row in rows:
        assert row.path.startswith(f"{col.collection_id}/") and row.path.endswith(".jpg")
        saved = cv2.imread(str(tmp_path / row.path))
        assert saved is not None and saved.shape[0] == saved.shape[1]  # a square, like the kit crop
    assert collector.drain() == []


def test_collector_outside_the_window_saves_nothing(tmp_path: Path) -> None:
    collector = Collector(tmp_path, now=lambda: T0 - timedelta(minutes=5))
    collector.update([_collection()], {}, max_people=4)
    image = np.zeros((50, 50, 3), dtype=np.uint8)
    try:
        assert collector.observe(CAMERA, T0, image, [_track(1, 0.1, 0.1, 0.5, 0.9)], []) == 0
    finally:
        collector.close()


def test_cut_out_and_back_keep_the_person_box() -> None:
    image = np.full((100, 200, 3), 255, dtype=np.uint8)
    picture, cut = cut_out(image, Box(x1=0.25, y1=0.2, x2=0.35, y2=0.8))
    assert picture.shape[0] == picture.shape[1]
    assert cut.y1 == pytest.approx(0.15 / 1.3, abs=0.02)
    crop = as_crop(picture, cut)
    assert crop.image.shape[:2] == (INPUT_SIZE, INPUT_SIZE)
    assert (crop.x1, crop.y1) == pytest.approx((cut.x1, cut.y1))
    upload = as_crop(np.zeros((100, 50, 3), dtype=np.uint8), Rect(x1=0, y1=0, x2=1, y2=1))
    assert (upload.x1, upload.x2, upload.y1, upload.y2) == pytest.approx((0.25, 0.75, 0.0, 1.0))


def test_best_scores_only_count_the_body_area() -> None:
    helmet = PpeItem("h", "Helmet", "helmet.", BodyArea.HEAD)
    crop = as_crop(np.zeros((INPUT_SIZE, INPUT_SIZE, 3), dtype=np.uint8), Rect(x1=0, y1=0, x2=1, y2=1))
    hits = [ItemHit("h", 0.4, 0.4, 0.05, 0.6, 0.15), ItemHit("h", 0.9, 0.4, 0.8, 0.6, 0.9)]
    assert best_scores(hits, crop, [helmet]) == {"h": 0.4}


def test_accuracy_maths() -> None:
    pairs = ((0.9, True), (0.5, True), (0.2, True), (0.6, False), (0.1, False))
    at = score_at(pairs, 0.3)
    assert (at.right, at.missed, at.false_alarms) == (3, 1, 1)
    best = best_of([score_at(pairs, lv) for lv in levels()])
    # 0.15 and 0.2 both give 4 right; a tie goes to the higher level.
    assert best.right == 4 and best.level == 0.2
    assert score_at(pairs, 0.15).right == 4 and score_at(pairs, 0.6).right == 2
    grid = levels()
    assert grid[0] == 0.05 and grid[-1] == 0.95 and len(grid) == 19
    result = summarize([ItemPairs("h", "Helmet", pairs)], 0.3, 5)
    item = result.items[0]
    assert item.marked == 5 and item.now.right == 3 and item.best.level == best.level
    assert result.best_level == best.level and result.best_marked == 5
