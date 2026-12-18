"""In-memory source for tests."""

from __future__ import annotations

from collections.abc import Sequence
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
