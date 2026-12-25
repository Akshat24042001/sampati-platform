"""Picture health checker: Healthy, or Unknown with exactly one named reason.

Blueprint 1.2 rule 1: when the picture cannot be trusted the count is Unknown, never 0. All maths
runs on a small grey thumbnail so it is cheap at about 5 checks a second per camera. Time comes only
from frame timestamps and the `now` given to `tick`, never the wall clock.

Rules:
- A condition must hold without a break for its seconds before the camera turns Unknown.
- Recovery needs `recover_seconds` with nothing holding, so the state does not flap.
- Before any frame has been seen the camera is Unknown (no_frames), never Healthy.
- Priority when several hold: no_frames > dark > frozen > blurred > moved.
- Blur needs a baseline (median sharpness of healthy frames); moved needs a reference edge map
  (set_reference, or the average of the first healthy `moved_seconds`). No baseline, no verdict.

Known weak spots (tune on real cameras in P1-14):
- An IR day/night switch changes brightness, sharpness and edges at once and can look like blurred
  or moved until the baseline and reference are relearned. Restart the checker or call
  set_reference after a planned switch.
- A freeze that keeps redrawing the on-screen clock is not seen as frozen (the clock pixels change).
- The first healthy minute is trusted as the reference. If the camera was already knocked, moved
  will not fire until set_reference is given a good image.
- A very slow drift out of focus or a slow pan can stay under the thresholds.
"""

from __future__ import annotations

import logging
from collections import deque
from dataclasses import dataclass
from datetime import UTC, datetime

import numpy as np
from numpy.typing import NDArray

from contracts.vision import CameraHealth, HealthReason
from vision.health.checks import (
    Grey,
    Hold,
    correlation,
    edge_map,
    grey_thumb,
    is_repeat,
    sharpness,
)
from vision.sources.base import Frame

log = logging.getLogger(__name__)

_MIN_BASELINE_SAMPLES = 10
_BASELINE_WINDOW = 600


@dataclass(frozen=True, slots=True)
class HealthConfig:
    """Thresholds. Seconds are of continuous holding; levels are on the grey thumbnail (0-255)."""

    no_frame_seconds: float = 10.0
    frozen_seconds: float = 30.0
    frozen_level: float = 0.5
    frozen_max_diff: float = 8.0
    dark_level: float = 18.0
    dark_seconds: float = 15.0
    blur_ratio: float = 0.35
    blur_seconds: float = 30.0
    moved_level: float = 0.5
    moved_seconds: float = 60.0
    recover_seconds: float = 5.0
    thumb_size: tuple[int, int] = (96, 54)


class HealthChecker:
    """Feed frames with observe(); call tick(now) when no frame arrives."""

    def __init__(self, camera_id: str, config: HealthConfig | None = None) -> None:
        self._id = camera_id
        self._cfg = config or HealthConfig()
        c = self._cfg
        self._dark = Hold(c.dark_seconds)
        self._frozen = Hold(c.frozen_seconds)
        self._blur = Hold(c.blur_seconds)
        self._moved = Hold(c.moved_seconds)
        self._sharps: deque[float] = deque(maxlen=_BASELINE_WINDOW)
        self._prev: Grey | None = None
        self._prev_t = 0.0
        self._last_t: float | None = None
        self._ref: Grey | None = None
        self._ref_sum: Grey | None = None
        self._ref_n = 0
        self._ref_start = 0.0
        self._clear_since: float | None = None
        self._current = CameraHealth(
            camera_id=camera_id, ts=datetime.fromtimestamp(0, UTC), reason=HealthReason.NO_FRAMES
        )

    @property
    def current(self) -> CameraHealth:
        return self._current

    def set_reference(self, image: NDArray[np.uint8]) -> None:
        """Use this image as the 'camera not moved' reference instead of learning one."""
        self._ref = edge_map(grey_thumb(image, self._cfg.thumb_size))
        self._ref_sum = None
        self._ref_n = 0

    def observe(self, frame: Frame) -> CameraHealth:
        ts = frame.meta.ts
        t = ts.timestamp()
        self._last_t = t
        grey = grey_thumb(frame.image, self._cfg.thumb_size)
        self._update(grey, t)
        self._prev, self._prev_t = grey, t
        return self._evaluate(ts)

    def assume(self, ts: datetime, reason: HealthReason | None) -> CameraHealth:
        """Catch-up: another checker already judged this moment. Take its answer as the current state."""
        self._last_t = ts.timestamp()
        self._clear_since = None
        self._current = CameraHealth(camera_id=self._id, ts=ts, reason=reason)
        return self._current

    def tick(self, now: datetime) -> CameraHealth:
        return self._evaluate(now)

    def _baseline(self) -> float | None:
        if len(self._sharps) < _MIN_BASELINE_SAMPLES:
            return None
        return float(np.median(np.fromiter(self._sharps, dtype=np.float64)))

    def _update(self, grey: Grey, t: float) -> None:
        c = self._cfg
        dark_now = float(grey.mean()) < c.dark_level
        self._dark.update(dark_now, t)
        frozen_now = self._prev is not None and is_repeat(self._prev, grey, c.frozen_level, c.frozen_max_diff)
        self._frozen.update(frozen_now, t, start=self._prev_t)
        sharp = sharpness(grey)
        edges = edge_map(grey)
        baseline = self._baseline()
        blur_now = baseline is not None and not dark_now and sharp < c.blur_ratio * baseline
        self._blur.update(blur_now, t)
        moved_now = self._ref is not None and not dark_now and correlation(edges, self._ref) < c.moved_level
        self._moved.update(moved_now, t)
        if not (dark_now or frozen_now or blur_now or moved_now) and self._raw(t) is None:
            self._sharps.append(sharp)
            self._learn_reference(edges, t)

    def _learn_reference(self, edges: Grey, t: float) -> None:
        if self._ref is not None:
            return
        if self._ref_sum is None:
            self._ref_sum, self._ref_n, self._ref_start = edges.copy(), 1, t
        else:
            self._ref_sum += edges
            self._ref_n += 1
        if t - self._ref_start >= self._cfg.moved_seconds:
            self._ref = np.asarray(self._ref_sum / self._ref_n, dtype=np.float32)

    def _raw(self, t: float) -> HealthReason | None:
        """The highest-priority condition holding right now, ignoring recovery."""
        if self._last_t is None or t - self._last_t > self._cfg.no_frame_seconds:
            return HealthReason.NO_FRAMES
        for reason, hold in (
            (HealthReason.DARK, self._dark),
            (HealthReason.FROZEN, self._frozen),
            (HealthReason.BLURRED, self._blur),
            (HealthReason.MOVED, self._moved),
        ):
            if hold.held(t):
                return reason
        return None

    def _evaluate(self, ts: datetime) -> CameraHealth:
        t = ts.timestamp()
        raw = self._raw(t)
        old = self._current.reason
        new = raw
        if raw is not None:
            self._clear_since = None
        elif old is not None:
            if self._clear_since is None:
                self._clear_since = t
            if t - self._clear_since < self._cfg.recover_seconds:
                new = old
        if new != old:
            log.info("camera %s health %s -> %s", self._id, old, new)
        self._current = CameraHealth(camera_id=self._id, ts=ts, reason=new)
        return self._current
