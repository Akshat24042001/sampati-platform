"""Detector interface (blueprint 2, 4.2)."""

from __future__ import annotations

from typing import Protocol

import numpy as np
from numpy.typing import NDArray

from contracts.vision import Detection, Thing


class Detector(Protocol):
    """Finds people in one H x W x 3 uint8 RGB image. Boxes are normalised 0-1."""

    @property
    def provider(self) -> str:
        """Name of the execution provider that really runs the model."""
        ...

    def detect(self, image: NDArray[np.uint8]) -> list[Detection]: ...

    def detect_things(self, image: NDArray[np.uint8]) -> tuple[list[Detection], list[Thing]]:
        """People as `detect` gives them, plus vehicles and animals, from one run."""
        ...
