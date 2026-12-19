"""In-memory source for tests."""

from __future__ import annotations

import threading
from collections.abc import Callable, Sequence
from datetime import datetime
from types import TracebackType
from typing import Self

import numpy as np

from contracts.vision import FrameMeta
from vision.sources.base import Frame


def make_frame(
    camera_id: str, index: int, ts: datetime, width: int = 64, height: int = 36, value: int = 0
) -> Frame:
    meta = FrameMeta(camera_id=camera_id, index=index, ts=ts, width=width, height=height)
    return Frame(meta=meta, image=np.full((height, width, 3), value, dtype=np.uint8))


class FakeSource:
    """Plays back the given frames once, then returns None."""

    def __init__(self, frames: Sequence[Frame]) -> None:
        self._frames = list(frames)
        self._pos = 0
        self.is_open = False

    def open(self) -> None:
        self.is_open = True
        self._pos = 0

    def read(self) -> Frame | None:
        if not self.is_open or self._pos >= len(self._frames):
            return None
        frame = self._frames[self._pos]
        self._pos += 1
        return frame

    def close(self) -> None:
        self.is_open = False

    def __enter__(self) -> Self:
        self.open()
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        tb: TracebackType | None,
    ) -> None:
        self.close()


class StallingSource(FakeSource):
    """Plays its frames, then blocks like a camera that stopped sending until `release`, then ends."""

    def __init__(self, frames: Sequence[Frame], on_frame: Callable[[Frame], None] | None = None) -> None:
        super().__init__(frames)
        self._on_frame = on_frame
        self._released = threading.Event()

    def release(self) -> None:
        self._released.set()

    def read(self) -> Frame | None:
        frame = super().read()
        if frame is None and self.is_open:
            self._released.wait()
        elif frame is not None and self._on_frame is not None:
            self._on_frame(frame)  # lets a test move its fake clock to the frame's time
        return frame

    def close(self) -> None:
        super().close()
        self._released.set()
