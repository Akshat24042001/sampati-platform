"""What a blocked view does to the counts (D70): Unknown behind the blocker, never Empty."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from pathlib import Path

import numpy as np

from contracts.vision import Box, Detection, FrameMeta, HealthReason, Point, ZoneDef, ZoneState
from vision.detect.fake import FakeDetector
from vision.health.blocked import BlockedConfig, BlockedWatch
from vision.health.checker import HealthChecker
from vision.pipeline import FrameResult, Pipeline
from vision.sources.base import Frame
from vision.tests.test_blocked import LEFT, RIGHT, Image, covered, scene
from vision.track.fake import FakeTracker
from vision.zones.counter import ZoneCounter

START = datetime(2026, 1, 1, tzinfo=UTC)
WORKER = Detection(box=Box(x1=0.7, y1=0.3, x2=0.8, y2=0.9), confidence=0.9)


def _zone(name: str, polygon: list[Point]) -> ZoneDef:
    return ZoneDef(zone_id=name, camera_ids=("c",), name=name, polygon=tuple(polygon), min_people=1)


def _pipe(watch: BlockedWatch) -> Pipeline:
    zones = [ZoneCounter(_zone("left", LEFT), 3.0), ZoneCounter(_zone("right", RIGHT), 3.0)]
    health = HealthChecker("c")
    return Pipeline(None, health, FakeDetector([[WORKER]]), FakeTracker(), zones, blocked=watch)


def _frame(image: Image, second: int) -> Frame:
    noise = np.random.default_rng(second).integers(0, 40, size=image.shape, dtype=np.uint8)
    h, w = image.shape[:2]
    meta = FrameMeta(camera_id="c", index=second, ts=START + timedelta(seconds=second), width=w, height=h)
    return Frame(meta=meta, image=np.minimum(image, 215) + noise)


def _play(pipe: Pipeline, image: Image, start: int, seconds: int) -> tuple[int, list[FrameResult]]:
    return start + seconds, [pipe.step(_frame(image, start + i)) for i in range(seconds)]


def test_the_open_half_still_counts_and_the_covered_half_is_unknown() -> None:
    pipe = _pipe(BlockedWatch(BlockedConfig()))
    t, clear = _play(pipe, scene(), 0, 90)
    assert [c.state for c in clear[-1].counts] == [ZoneState.EMPTY, ZoneState.COVERED]
    t, blocked = _play(pipe, covered(scene(), 0.5), t, 80)
    last = blocked[-1]
    assert last.health.reason is HealthReason.BLOCKED
    assert 40 <= last.health.covered_percent <= 60
    assert [c.state for c in last.counts] == [ZoneState.UNKNOWN, ZoneState.COVERED]
    assert last.counts[0].count is None
    _, again = _play(pipe, scene(), t, 30)
    assert again[-1].health.healthy
    assert again[-1].counts[0].state is ZoneState.EMPTY


def test_a_still_blocker_over_everything_is_called_blocked_not_frozen() -> None:
    pipe = _pipe(BlockedWatch(BlockedConfig()))
    t, _ = _play(pipe, scene(), 0, 90)
    flat = np.full_like(scene(), 120)
    still = [pipe.step(Frame(meta=_frame(flat, t + i).meta, image=flat)) for i in range(120)]
    assert still[-1].health.reason is HealthReason.BLOCKED
    assert all(c.state is ZoneState.UNKNOWN for c in still[-1].counts)


def test_a_turned_camera_reads_moved_and_counts_nothing() -> None:
    pipe = _pipe(BlockedWatch(BlockedConfig()))
    t, _ = _play(pipe, scene(), 0, 90)
    _, turned = _play(pipe, scene(seed=9), t, 90)
    assert turned[-1].health.reason is HealthReason.MOVED
    assert all(c.state is ZoneState.UNKNOWN for c in turned[-1].counts)


def test_saved_video_checked_later_does_not_change_the_normal_view(tmp_path: Path) -> None:
    path = tmp_path / "c.npz"
    pipe = _pipe(BlockedWatch(BlockedConfig(), path, save=False))
    _play(pipe, scene(), 0, 90)
    assert not path.exists()
