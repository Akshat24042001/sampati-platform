"""Stream copy of a real clip into short files that play (a file stands in for the go2rtc stream)."""

from __future__ import annotations

import threading
from datetime import UTC, datetime, timedelta
from pathlib import Path

import av
import pytest

import buffer.segments as segments
from buffer.recorder import record_once
from contracts.buffer import BufferSettings

CLIPS = Path(__file__).resolve().parents[2] / "tests" / "clips"


def test_copies_a_clip_into_playable_segments(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    clips = sorted(CLIPS.glob("*.mp4")) if CLIPS.is_dir() else []
    if not clips:
        pytest.skip("no test clip")
    monkeypatch.setattr(segments, "SEGMENT_SECONDS", 3.0)
    tick = iter(range(1000))
    now = lambda: datetime(2026, 12, 19, tzinfo=UTC) + timedelta(minutes=next(tick))  # noqa: E731
    record_once(str(clips[0]), tmp_path, "cam", threading.Event(), now, BufferSettings())
    files = sorted((tmp_path / "cam").glob("*.mkv"))
    assert len(files) >= 2
    for f in files:
        with av.open(str(f)) as c:
            assert sum(1 for _ in c.decode(video=0)) > 0
