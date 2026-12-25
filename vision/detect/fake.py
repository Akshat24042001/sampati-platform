"""Scripted detector for tests of everything that sits after detection."""

from __future__ import annotations

from collections.abc import Sequence

import numpy as np
from numpy.typing import NDArray

from contracts.vision import Detection, Thing


class FakeDetector:
    """Returns the scripted list for each call in order. After the script ends it repeats the last."""

    def __init__(
        self,
        script: Sequence[Sequence[Detection]],
        provider: str = "FakeProvider",
        things: Sequence[Thing] = (),
    ) -> None:
        if not script:
            raise ValueError("script needs at least one entry")
        self._script = [list(step) for step in script]
        self._provider = provider
        self.calls = 0
        self.things = list(things)

    @property
    def provider(self) -> str:
        return self._provider

    def detect(self, image: NDArray[np.uint8]) -> list[Detection]:
        step = self._script[min(self.calls, len(self._script) - 1)]
        self.calls += 1
        return list(step)

    def detect_things(self, image: NDArray[np.uint8]) -> tuple[list[Detection], list[Thing]]:
        return self.detect(image), list(self.things)
