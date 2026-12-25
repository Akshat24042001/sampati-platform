"""Picture strip (A-11): capture times, memory ring, blur and shrink, saving."""

from __future__ import annotations

import asyncio
from datetime import UTC, datetime, timedelta
from pathlib import Path

import numpy as np

from contracts.vision import Box
from vision.rules.engine import Waiting
from vision.strip import StripConfig, StripKeeper, capture_times, save_strip, shrink

T0 = datetime(2026, 1, 1, 14, 2, 10, tzinfo=UTC)


def _img(width: int = 1280, height: int = 720) -> np.ndarray:
    return np.full((height, width, 3), 200, dtype=np.uint8)


def _sec(s: float) -> datetime:
    return T0 + timedelta(seconds=s)


def test_capture_times_spread_over_the_wait() -> None:
    assert capture_times(T0, 90, 4) == [T0, _sec(30), _sec(60)]  # the alert at 90 s is the fourth
    assert capture_times(T0, 0, 4) == []
    assert capture_times(T0, 60, 1) == []


def test_shrink_keeps_shape_ratio() -> None:
    assert shrink(_img(), 640).shape == (360, 640, 3)
    assert shrink(_img(320, 180), 640).shape == (180, 320, 3)


def test_keeper_takes_one_frame_per_slot_and_the_alert() -> None:
    keeper = StripKeeper(StripConfig(frames=4, max_width=640))
    waiting = [Waiting("r1", "z1", T0, 90)]
    for s in range(0, 90, 5):  # a frame every 5 s
        keeper.observe(waiting, _sec(s), _img(), [], blur=False)
    alert = keeper.alert_frame(_sec(90), _img(), [], blur=False)
    frames = keeper.take("r1", "z1", T0, alert)
    assert [f.ts for f in frames] == [T0, _sec(30), _sec(60), _sec(90)]
    assert all(f.image.shape == (360, 640, 3) for f in frames)
    assert keeper.take("r1", "z1", T0, alert) == []  # taken once, memory freed


def test_restarted_wait_drops_old_frames() -> None:
    keeper = StripKeeper(StripConfig(frames=4, max_width=640))
    keeper.observe([Waiting("r1", "z1", T0, 90)], T0, _img(), [], blur=False)
    keeper.observe([], _sec(40), _img(), [], blur=False)  # camera Unknown: the wait restarted
    later = _sec(50)
    keeper.observe([Waiting("r1", "z1", later, 90)], later, _img(), [], blur=False)
    frames = keeper.take("r1", "z1", later, None)
    assert [f.ts for f in frames] == [later]


def test_frames_are_blurred_before_they_are_kept() -> None:
    keeper = StripKeeper(StripConfig(frames=3, max_width=1280))
    image = np.zeros((720, 1280, 3), dtype=np.uint8)
    image[0:40, 0:40] = 255  # a sharp detail in the head area
    image[0:40:2, 0:40] = 0
    box = Box(x1=0.0, y1=0.0, x2=0.1, y2=0.4)
    keeper.observe([Waiting("r1", "z1", T0, 60)], T0, image, [box], blur=True)
    (kept,) = keeper.take("r1", "z1", T0, None)
    assert not np.array_equal(kept.image[0:40, 0:40], image[0:40, 0:40])


def test_save_strip_writes_in_order(tmp_path: Path) -> None:
    keeper = StripKeeper(StripConfig(frames=3, max_width=320))
    keeper.observe([Waiting("r1", "z1", T0, 60)], T0, _img(), [], blur=False)
    frames = keeper.take("r1", "z1", T0, keeper.alert_frame(_sec(60), _img(), [], blur=False))
    saved = asyncio.run(save_strip(tmp_path, "site/2026-01-01/inc", frames))
    assert [(p.path, p.position, p.taken_at) for p in saved] == [
        ("site/2026-01-01/inc-strip-0.jpg", 0, T0),
        ("site/2026-01-01/inc-strip-1.jpg", 1, _sec(60)),
    ]
    assert all((tmp_path / p.path).is_file() for p in saved)
