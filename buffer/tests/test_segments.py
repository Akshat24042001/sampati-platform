"""Segment cutting on a fake packet stream, and pruning with a fake disk."""

from __future__ import annotations

import itertools
import os
from datetime import UTC, datetime, timedelta
from pathlib import Path

from buffer.prune import GB, prune
from buffer.segments import EXTENSION, SEGMENT_SECONDS, segment_path, should_cut

KEY_GAP = 2.0  # seconds between key frames in the fake stream
FPS = 5


def fake_packets(seconds: float) -> list[tuple[float, bool]]:
    count = int(seconds * FPS)
    return [(i / FPS, (i / FPS) % KEY_GAP == 0) for i in range(count)]


def cut_points(packets: list[tuple[float, bool]]) -> list[float]:
    cuts: list[float] = []
    start: float | None = None
    for ts, key in packets:
        if should_cut(key, ts, start):
            cuts.append(ts)
            start = ts
    return cuts


def test_segments_are_one_minute_within_a_key_frame_gap() -> None:
    cuts = cut_points(fake_packets(400))
    assert len(cuts) >= 6
    for a, b in itertools.pairwise(cuts):
        assert SEGMENT_SECONDS <= b - a < SEGMENT_SECONDS + KEY_GAP


def test_waits_for_first_key_frame() -> None:
    packets = [(0.0, False), (0.2, False), (0.4, True), (0.6, False)]
    assert cut_points(packets) == [0.4]


def test_segment_name() -> None:
    path = segment_path(Path("b"), "cam1", datetime(2026, 12, 19, 9, 5, tzinfo=UTC))
    assert path == Path("b/cam1/20261219-0905" + EXTENSION)


NOW = datetime(2026, 12, 19, 12, 0, tzinfo=UTC)


def make(root: Path, camera: str, name: str, age_hours: float) -> Path:
    path = root / camera / (name + EXTENSION)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(b"x")
    stamp = (NOW - timedelta(hours=age_hours)).timestamp()
    os.utime(path, (stamp, stamp))
    return path


def test_prune_by_age_keeps_newest_file(tmp_path: Path) -> None:
    old = make(tmp_path, "c1", "a", 30)
    mid = make(tmp_path, "c1", "b", 10)
    newest = make(tmp_path, "c2", "c", 40)  # only file of its camera: may be open, kept
    assert prune(tmp_path, 24, 5, NOW, lambda _: 100 * GB) == 1
    assert not old.exists()
    assert mid.exists()
    assert newest.exists()


def test_prune_by_disk_deletes_oldest_first(tmp_path: Path) -> None:
    files = [make(tmp_path, "c1", f"f{i}", 5 - i) for i in range(4)]  # f0 oldest, f3 newest
    gone = [0]

    def free(_: Path) -> int:
        return (10 + 2 * sum(1 for f in files if not f.exists())) * GB  # each delete frees 2 GB

    gone[0] = prune(tmp_path, 24, 14, NOW, free)
    assert gone[0] == 2
    assert [f.exists() for f in files] == [False, False, True, True]


def test_prune_never_touches_newest_even_when_disk_full(tmp_path: Path) -> None:
    files = [make(tmp_path, "c1", f"f{i}", 5 - i) for i in range(3)]
    prune(tmp_path, 24, 500, NOW, lambda _: 0)
    assert [f.exists() for f in files] == [False, False, True]
