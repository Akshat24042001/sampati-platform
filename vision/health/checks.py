"""Pure picture maths for the health checker. Everything works on a small grey thumbnail."""

from __future__ import annotations

from itertools import pairwise

import cv2
import numpy as np
from numpy.typing import NDArray

Grey = NDArray[np.float32]

PATTERN_BLUR = 2.0  # thumbnail cells; 2 told light from movement better than 3 or 5 (D65)
PATTERN_FLOOR = 2.0  # grey levels: keeps noise on plain walls from counting as detail
SHIFT_CELLS = 6  # how far a shift is looked for, about 6 % of the picture's width

_LUMA = np.array([0.299, 0.587, 0.114], dtype=np.float32)


def _shrink(a: Grey, n: int, axis: int) -> Grey:
    """Area-average one axis down to n cells (nearest-cell pick if it is smaller than n)."""
    size = a.shape[axis]
    if size < n:
        idx = (np.arange(n) * size) // n
        return np.asarray(np.take(a, idx, axis=axis), dtype=np.float32)
    edges = np.linspace(0, size, n + 1).astype(np.intp)
    sums = np.add.reduceat(a, edges[:-1], axis=axis)
    shape = [1] * a.ndim
    shape[axis] = n
    counts = np.diff(edges).astype(np.float32).reshape(shape)
    return np.asarray(sums / counts, dtype=np.float32)


def grey_thumb(image: NDArray[np.uint8], size: tuple[int, int]) -> Grey:
    """RGB uint8 HxWx3 to a grey float thumbnail of size (width, height), rows by columns."""
    width, height = size
    if image.shape[0] < height:
        grey = np.asarray(image.astype(np.float32) @ _LUMA, dtype=np.float32)
        return _shrink(_shrink(grey, height, 0), width, 1)
    # Rows are averaged before anything is turned into float: a float copy of a full picture took most of
    # the time of a check (about 45 of 50 ms at 1080p).
    edges = np.linspace(0, image.shape[0], height + 1).astype(np.intp)
    rows = np.empty((height, image.shape[1], 3), dtype=np.float32)
    for i, (first, last) in enumerate(pairwise(edges)):
        rows[i] = cv2.reduce(image[first:last], 0, cv2.REDUCE_SUM, dtype=cv2.CV_32F)[0] / (last - first)
    return _shrink(np.asarray(rows @ _LUMA, dtype=np.float32), width, 1)


def is_repeat(prev: Grey, cur: Grey, level: float, max_diff: float) -> bool:
    """True when two thumbnails are nearly identical, as a firmware freeze repeats a frame.

    A ticking on-screen clock changes a few pixels a lot: the mean stays tiny but the largest
    difference is big, so it is not a repeat. Sensor noise lifts the mean above the level.
    """
    diff = np.abs(cur - prev)
    return bool(diff.mean() < level and diff.max() <= max_diff)


def sharpness(grey: Grey) -> float:
    """Variance of a 3x3 Laplacian. Higher means more fine detail."""
    c = grey[1:-1, 1:-1]
    lap = grey[:-2, 1:-1] + grey[2:, 1:-1] + grey[1:-1, :-2] + grey[1:-1, 2:] - 4.0 * c
    return float(lap.var())


def pattern(grey: Grey) -> Grey:
    """The picture with its light taken out: each cell against its close surroundings, in units of the local
    contrast. Dusk, lamps and night vision change the light and keep this; a turned camera changes it."""
    mean = cv2.GaussianBlur(grey, (0, 0), PATTERN_BLUR)
    spread = np.sqrt(np.maximum(cv2.GaussianBlur(grey * grey, (0, 0), PATTERN_BLUR) - mean * mean, 0.0))
    return np.asarray((grey - mean) / (spread + PATTERN_FLOOR), dtype=np.float32)


def correlation(a: Grey, b: Grey) -> float:
    """Pearson correlation of two maps. Two flat maps agree (1.0); one flat map does not (0.0)."""
    da = a - a.mean()
    db = b - b.mean()
    na = float(np.sqrt((da * da).sum()))
    nb = float(np.sqrt((db * db).sum()))
    if na < 1e-6 and nb < 1e-6:
        return 1.0
    if na < 1e-6 or nb < 1e-6:
        return 0.0
    return float((da * db).sum() / (na * nb))


def fits_elsewhere(view: Grey, ref: Grey) -> bool:
    """True when the view lies better over the reference after a shift than in place: the camera was turned
    a little. Another light lowers the fit everywhere, but it stays best in place."""
    n = SHIFT_CELLS
    fit = cv2.matchTemplate(ref, view[n:-n, n:-n], cv2.TM_CCOEFF_NORMED)
    in_place = float(fit[n, n])
    fit[n - 1 : n + 2, n - 1 : n + 2] = -1.0  # one cell is within the wobble of a mount
    return float(fit.max()) > in_place


class Hold:
    """Tracks how long a condition has held without a break. Times are plain seconds."""

    def __init__(self, seconds: float) -> None:
        self._seconds = seconds
        self._since: float | None = None

    def update(self, active: bool, t: float, start: float | None = None) -> None:
        """Feed one observation. `start` backdates the beginning of a new run of active."""
        if not active:
            self._since = None
        elif self._since is None:
            self._since = t if start is None else start

    def reset(self) -> None:
        self._since = None

    def held(self, now: float) -> bool:
        return self._since is not None and now - self._since >= self._seconds
