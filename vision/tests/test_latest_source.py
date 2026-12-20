"""A slow check must skip old frames, not stop reading: the stream is drained however slow the checks are."""

from __future__ import annotations

import threading
import time
from datetime import UTC, datetime, timedelta
from typing import cast

import numpy as np

from contracts.vision import FrameMeta
from vision.sources.base import Frame, VideoSource
from vision.sources.latest import LatestFrameSource

T0 = datetime(2026, 12, 20, 7, 0, tzinfo=UTC)
WAIT_S = 5.0


def _frame(index: int) -> Frame:
    meta = FrameMeta(camera_id="cam", index=index, ts=T0 + timedelta(seconds=index), width=2, height=2)
    return Frame(meta=meta, image=np.zeros((2, 2, 3), dtype=np.uint8))


class _Burst:
    """Hands out `count` frames as fast as asked, then ends. Records the reads and the close."""

    def __init__(self, count: int) -> None:
        self.count = count
        self.reads = 0
        self.closed = False
        self.drained = threading.Event()

    def open(self) -> None:
        return None

    def read(self) -> Frame | None:
        if self.reads >= self.count:
            self.drained.set()
            return None
        self.reads += 1
        return _frame(self.reads - 1)

    def close(self) -> None:
        self.closed = True


def test_a_slow_reader_gets_the_newest_frame_and_the_stream_is_drained_meanwhile() -> None:
    burst = _Burst(50)
    source = LatestFrameSource(cast(VideoSource, burst))
    source.open()
    # The caller is busy with a slow check; the reader thread must keep pulling regardless.
    assert burst.drained.wait(WAIT_S)
    frame = source.read()
    assert frame is not None and frame.meta.index == 49  # newest wins
    assert source.read() is None  # stream ended, nothing older is handed out
    source.close()
    assert burst.reads == 50 and source.skipped == 49 and burst.closed


def test_a_fast_reader_gets_every_frame_in_order() -> None:
    class _Paced(_Burst):
        def read(self) -> Frame | None:
            time.sleep(0.01)
            return super().read()

    source = LatestFrameSource(cast(VideoSource, _Paced(5)))
    with source:
        got = []
        while (frame := source.read()) is not None:
            got.append(frame.meta.index)
    assert got == sorted(got) and got[-1] == 4 and len(got) + source.skipped == 5
