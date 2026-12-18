"""Tracker interface: gives people in successive frames a stable id."""

from __future__ import annotations

from collections.abc import Sequence
from typing import Protocol

from contracts.vision import Detection, Track


class Tracker(Protocol):
    """Boxes are normalised 0-1; frame size is only for trackers that work in pixels."""

    def update(self, detections: Sequence[Detection], frame_width: int, frame_height: int) -> list[Track]: ...

    def reset(self) -> None: ...
