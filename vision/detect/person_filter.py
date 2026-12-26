"""Each camera's own "how sure" and "smallest person" limits, over a detector that cameras share (D59).

The shared model reports people down to the lowest values the settings allow; every camera drops what
is under its own limits. Vehicles and animals are not changed by these two settings.

A camera's limits decide who is counted, never who is blurred: `look` also gives the heads to hide.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
from numpy.typing import NDArray

from contracts.vision import Box, Detection, Thing
from vision.detect.base import Detector

# The lowest values the settings registry allows; the shared model is built with these.
LOWEST_CONFIDENCE = 0.10  # detect.min_confidence
LOWEST_HEIGHT = 0.01  # detect.min_person_height


@dataclass(frozen=True, slots=True)
class PersonLimits:
    min_confidence: float = 0.40  # detect.min_confidence
    min_height: float = 0.04  # detect.min_person_height, share of picture height

    def keep(self, found: list[Detection]) -> list[Detection]:
        return [
            d for d in found if d.confidence >= self.min_confidence and d.box.y2 - d.box.y1 >= self.min_height
        ]


@dataclass(frozen=True, slots=True)
class Seen:
    """One run of the model for one camera."""

    people: list[Detection]  # counted: inside the camera's limits
    heads: list[Box]  # to blur: the counted people and those the limits left out
    things: list[Thing]
    blur: bool = True  # privacy.head_blur of the camera


class PersonFilter:
    """A `Detector` for one camera. `limits` is swapped whole when the settings change."""

    def __init__(self, detector: Detector, limits: PersonLimits) -> None:
        # The catch-up borrows the live camera's detector: filter the shared model once, not twice.
        self._shared = detector.shared if isinstance(detector, PersonFilter) else detector
        self.limits = limits
        self.blur = True

    @property
    def shared(self) -> Detector:
        return self._shared

    @property
    def provider(self) -> str:
        return self._shared.provider

    def detect(self, image: NDArray[np.uint8]) -> list[Detection]:
        return self.limits.keep(self._shared.detect(image))

    def detect_things(self, image: NDArray[np.uint8]) -> tuple[list[Detection], list[Thing]]:
        people, things = self._shared.detect_things(image)
        return self.limits.keep(people), things

    def look(self, image: NDArray[np.uint8], want_things: bool = False) -> Seen:
        limits = self.limits  # one read, so a settings change cannot split this frame
        found, things = _run(self._shared, image, want_things)
        # Raising a setting never unblurs: at least the default sureness, at any height.
        floor = min(limits.min_confidence, PersonLimits().min_confidence)
        return Seen(limits.keep(found), [d.box for d in found if d.confidence >= floor], things, self.blur)


def _run(
    detector: Detector, image: NDArray[np.uint8], want_things: bool
) -> tuple[list[Detection], list[Thing]]:
    if want_things:
        return detector.detect_things(image)
    return detector.detect(image), []


def look(detector: Detector, image: NDArray[np.uint8], want_things: bool = False) -> Seen:
    """`PersonFilter.look`, or everyone found by a detector that has no camera limits."""
    if isinstance(detector, PersonFilter):
        return detector.look(image, want_things)
    found, things = _run(detector, image, want_things)
    return Seen(found, [d.box for d in found], things)
