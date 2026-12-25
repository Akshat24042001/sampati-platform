"""Picture strip (A-11): a few blurred frames spread over a rule's waiting time, kept in memory.

While a rule waits, frames are taken at evenly spaced times from the start of the waiting time; the
alert frame is added when it fires. Only blurred, shrunk copies are held, at most `frames - 1` per
waiting rule and zone, and none touch the disk until the incident opens. A camera that cannot see
restarts the waiting time in the rule engine, so frames from before a gap are dropped with it.
"""

from __future__ import annotations

import asyncio
import logging
from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from pathlib import Path

import cv2
import numpy as np
from numpy.typing import NDArray

from contracts.vision import Box
from vision.blur import blur_heads, save_jpeg
from vision.rules.engine import Waiting

log = logging.getLogger(__name__)

DEFAULT_STRIP_FRAMES = 4  # incident.strip_frames
DEFAULT_STRIP_WIDTH = 640  # incident.strip_max_width


@dataclass(frozen=True, slots=True)
class StripConfig:
    frames: int = DEFAULT_STRIP_FRAMES
    max_width: int = DEFAULT_STRIP_WIDTH


@dataclass(frozen=True, slots=True)
class StripFrame:
    ts: datetime
    image: NDArray[np.uint8]


@dataclass(frozen=True, slots=True)
class StripPicture:
    """One saved strip picture: its path inside the media folder, order and frame time."""

    path: str
    position: int
    taken_at: datetime


@dataclass
class _Ring:
    since: datetime
    frames: list[StripFrame] = field(default_factory=list)


def capture_times(since: datetime, wait_seconds: float, count: int) -> list[datetime]:
    """When to take the frames before the alert: `count - 1` evenly spaced from the start.

    The alert frame is the last of `count`. A rule with no waiting time has no strip.
    """
    if count < 2 or wait_seconds <= 0:
        return []
    step = wait_seconds / (count - 1)
    return [since + timedelta(seconds=step * i) for i in range(count - 1)]


def shrink(image: NDArray[np.uint8], max_width: int) -> NDArray[np.uint8]:
    """A copy no wider than `max_width`, same shape ratio."""
    height, width = image.shape[:2]
    if width <= max_width:
        return image.copy()
    size = (max_width, max(1, round(height * max_width / width)))
    return np.asarray(cv2.resize(image, size, interpolation=cv2.INTER_AREA), dtype=np.uint8)


def prepare(image: NDArray[np.uint8], boxes: Sequence[Box], blur: bool, max_width: int) -> NDArray[np.uint8]:
    """Blur first (on the full picture, where the boxes fit), then shrink."""
    return shrink(blur_heads(image, boxes) if blur else image, max_width)


class StripKeeper:
    def __init__(self, config: StripConfig) -> None:
        self._config = config
        self._rings: dict[tuple[str, str], _Ring] = {}

    def set_config(self, config: StripConfig) -> None:
        if config != self._config:
            self._config = config
            self._rings.clear()

    def reset(self) -> None:
        self._rings.clear()

    def observe(
        self,
        waiting: Sequence[Waiting],
        ts: datetime,
        image: NDArray[np.uint8],
        boxes: Sequence[Box],
        blur: bool,
    ) -> None:
        """Keep the frame for every waiting rule whose next capture time has come."""
        live = {(w.rule_id, w.subject_id): w for w in waiting}
        self._rings = {k: r for k, r in self._rings.items() if k in live and live[k].since == r.since}
        prepared: NDArray[np.uint8] | None = None
        for key, w in live.items():
            ring = self._rings.setdefault(key, _Ring(w.since))
            times = capture_times(w.since, w.wait_seconds, self._config.frames)
            if len(ring.frames) >= len(times) or ts < times[len(ring.frames)]:
                continue
            if prepared is None:
                prepared = prepare(image, boxes, blur, self._config.max_width)
            ring.frames.append(StripFrame(ts, prepared))

    def take(
        self,
        rule_id: str,
        subject_id: str,
        since: datetime,
        alert: StripFrame | None,
    ) -> list[StripFrame]:
        """The frames of this waiting time plus the alert frame, in time order. Empty without a ring."""
        ring = self._rings.pop((rule_id, subject_id), None)
        if ring is None or ring.since != since or not ring.frames:
            return []
        return [*ring.frames, *([] if alert is None else [alert])]

    def alert_frame(
        self, ts: datetime, image: NDArray[np.uint8], boxes: Sequence[Box], blur: bool
    ) -> StripFrame:
        return StripFrame(ts, prepare(image, boxes, blur, self._config.max_width))


async def save_strip(media: Path, base: str, frames: Sequence[StripFrame]) -> list[StripPicture]:
    """Write the strip as `<base>-strip-<n>.jpg` inside the media folder. A failed write skips it."""
    out: list[StripPicture] = []
    for position, frame in enumerate(frames):
        rel = f"{base}-strip-{position}.jpg"
        try:
            await asyncio.to_thread(save_jpeg, frame.image, media / rel)
        except OSError:
            log.exception("strip picture %d not saved for %s", position, base)
            continue
        out.append(StripPicture(rel, position, frame.ts))
    return out
