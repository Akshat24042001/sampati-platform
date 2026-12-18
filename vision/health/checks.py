"""Pure picture maths for the health checker. Everything works on a small grey thumbnail."""

from __future__ import annotations

import numpy as np
from numpy.typing import NDArray

Grey = NDArray[np.float32]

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
    grey = np.asarray(image.astype(np.float32) @ _LUMA, dtype=np.float32)
    return _shrink(_shrink(grey, height, 0), width, 1)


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


def edge_map(grey: Grey) -> Grey:
    """Gradient magnitude (sum of absolute row and column steps), one cell smaller each way."""
    gx = np.abs(np.diff(grey, axis=1))[:-1, :]
    gy = np.abs(np.diff(grey, axis=0))[:, :-1]
    return np.asarray(gx + gy, dtype=np.float32)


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

    def held(self, now: float) -> bool:
        return self._since is not None and now - self._since >= self._seconds
