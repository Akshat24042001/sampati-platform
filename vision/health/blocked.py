"""Something in front of the camera (D70). Runs on this PC, no outside service.

The normal view is learned as a pattern with its light taken out (D65), cut into tiles. A tile is lost when
it no longer looks like its normal self. Only solid patches of lost tiles count: a blocker is one solid thing,
while people, chairs and light change a tile here and there. When enough stays lost, the camera is
blocked. Only zones behind the lost tiles become Unknown: the rest of the view still counts.

Rules:
- Day and night vision have their own normal view, because the picture is so different.
- Tiles with a person in them are left out: someone standing close is not a blocker.
- Nothing is learned while the view is blocked. Small lasting changes, such as a moved chair, become part of
  the normal view after `ADOPT_SECONDS`, so they never add up to an alert.
- The normal view is kept on disk as a small pattern, not a picture, so a blocker that is there when Sampati
  starts is still found. "This is the new normal view" (`learn_from`) throws it away.

Known weak spots: under about a quarter of the view it cannot tell a blocker from evening light. Plain walls
have no pattern, so a blocker only in front of a plain wall is not seen. If the very first view is already
blocked, it is learned as normal.
"""

from __future__ import annotations

import logging
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import cv2
import numpy as np
from numpy.typing import NDArray

from contracts.vision import Box, Point
from vision.health.checks import Grey, Hold, grey_thumb, pattern
from vision.zones.geometry import point_in_polygon

log = logging.getLogger(__name__)

SHARES = {"small": 0.22, "medium": 0.35, "large": 0.50}  # health.blocked_amount
THUMB = (160, 90)
CELL = 10  # thumbnail cells per tile side
ROWS, COLS = THUMB[1] // CELL, THUMB[0] // CELL
FLAT = 0.25  # a normal tile with less pattern than this says nothing
LOST = 0.35  # correlation below this: the tile no longer looks like itself
PATCH = 3  # tiles
CLEAR_SHARE = 0.6  # clears below this part of the alert share, so it does not flicker
CLEAR_SECONDS = 10.0
LOOK_SECONDS = 1.0  # one look a second is plenty for something that must stay a minute
LEARN_SECONDS = 60.0
FOLLOW_SECONDS = 600.0
ADOPT_SECONDS = 1800.0
SAVE_SECONDS = 600.0
MIN_TILES = 20  # fewer tiles to judge by: no verdict
ZONE_LOST = 0.3  # part of a zone's tiles that may be lost before its count is not trusted
TURNED_SHARE = 0.8  # nearly everything changed and the new view has detail of its own: the camera was turned
COLOUR_FLOOR = 4.0  # night vision has no colour


@dataclass(frozen=True, slots=True)
class BlockedConfig:
    enabled: bool = True
    share: float = SHARES["medium"]
    seconds: float = 60.0
    learn_from: int = 0  # changes when a person says the view is right as it is now


@dataclass(slots=True)
class _Normal:
    total: Grey
    count: int
    started: float
    ready: bool = False
    learned_at: float = 0.0


def _tiles(view: Grey) -> Grey:
    """(rows, cols, cells) of one pattern."""
    cut = view.reshape(ROWS, CELL, COLS, CELL).swapaxes(1, 2)
    return np.asarray(cut.reshape(ROWS, COLS, CELL * CELL), dtype=np.float32)


def _night(image: NDArray[np.uint8]) -> bool:
    small = image[::16, ::16].astype(np.int16)
    return float((small.max(axis=2) - small.min(axis=2)).mean()) < COLOUR_FLOOR


def _alike(now: Grey, normal: Grey) -> Grey:
    """Correlation of each tile with its normal self."""
    a = now - now.mean(axis=2, keepdims=True)
    b = normal - normal.mean(axis=2, keepdims=True)
    size = np.sqrt((a * a).sum(axis=2) * (b * b).sum(axis=2))
    return np.asarray((a * b).sum(axis=2) / np.maximum(size, 1e-6), dtype=np.float32)


def _solid(lost: NDArray[np.bool_], judged: NDArray[np.bool_]) -> NDArray[np.bool_]:
    """Lost tiles that belong to a patch at least three tiles wide and high. Tiles nobody can judge, such as
    a plain wall, do not break a patch."""
    filled = np.pad((lost | ~judged).astype(np.uint8), 1, mode="edge")
    opened = cv2.morphologyEx(filled, cv2.MORPH_OPEN, np.ones((PATCH, PATCH), np.uint8))
    return np.asarray(lost & (opened[1:-1, 1:-1] > 0))


def _under(boxes: Sequence[Box]) -> NDArray[np.bool_]:
    """Tiles touched by a person."""
    out = np.zeros((ROWS, COLS), dtype=np.bool_)
    for b in boxes:
        top, left = int(max(b.y1, 0.0) * ROWS), int(max(b.x1, 0.0) * COLS)
        out[top : int(np.ceil(min(b.y2, 1.0) * ROWS)), left : int(np.ceil(min(b.x2, 1.0) * COLS))] = True
    return out


class BlockedWatch:
    def __init__(self, config: BlockedConfig, path: Path | None = None, *, save: bool = True) -> None:
        self._cfg = config
        self._path, self._save = path, save
        self._normal: dict[bool, _Normal] = {}
        self._last: float | None = None
        self._saved_at: float | None = None
        self._lost_since = np.full((ROWS, COLS), np.nan)
        self._lost = np.zeros((ROWS, COLS), dtype=np.bool_)
        self._known = np.zeros((ROWS, COLS), dtype=np.bool_)
        self._hold, self._clear = Hold(config.seconds), Hold(CLEAR_SECONDS)
        self.blocked = False
        self.turned = False
        self.percent = 0
        self._load()

    def replace_config(self, config: BlockedConfig) -> bool:
        """True when the normal view was thrown away and is learned again."""
        old, self._cfg = self._cfg, config
        if config.seconds != old.seconds:
            self._hold = Hold(config.seconds)
        if not config.enabled:
            self._open()
        if config.learn_from == old.learn_from:
            return False
        self._normal.clear()
        self._open()
        self._saved_at = None
        return True

    def _open(self) -> None:
        self.blocked, self.turned, self.percent = False, False, 0
        self._hold.reset()
        self._clear.reset()
        self._lost[:], self._lost_since[:] = False, np.nan

    def observe(self, image: NDArray[np.uint8], t: float, people: Sequence[Box], *, learn: bool) -> None:
        """One picture. `learn` is False when the picture itself is in doubt."""
        if not self._cfg.enabled or (self._last is not None and 0 <= t - self._last < LOOK_SECONDS):
            return
        self._last = t
        view = pattern(grey_thumb(image, THUMB))
        night, hidden = self._mode(_night(image), view), _under(people)
        normal = self._normal.get(night)
        if normal is None or not normal.ready:
            if learn and not self.blocked:
                self._start(night, view, t)
            return
        now, was = _tiles(view), _tiles(normal.total)
        self._judge(now, was, hidden, t)
        if learn and not self.blocked and self._hold.held(t) is False:
            self._follow(normal, now, was, hidden, t)

    def _mode(self, night: bool, view: Grey) -> bool:
        """A grey cover has no colour, like night vision. Night vision still shows the place, a cover does
        not: with little detail left, the picture is compared with the other normal view."""
        other = self._normal.get(not night)
        own = self._normal.get(night)
        if other is None or not other.ready or (own is not None and own.ready):
            return night
        detail = float((_tiles(view).std(axis=2) >= FLAT).mean())
        usual = float((_tiles(other.total).std(axis=2) >= FLAT).mean())
        return night if detail >= usual / 2 else not night

    def _judge(self, now: Grey, was: Grey, hidden: NDArray[np.bool_], t: float) -> None:
        self._known = np.asarray(was.std(axis=2) >= FLAT)
        judged = self._known & ~hidden
        if int(judged.sum()) < max(MIN_TILES, int(self._known.sum()) // 3):
            return
        self._lost = _solid(judged & (_alike(now, was) < LOST), judged)
        self._lost_since = np.where(
            self._lost, np.where(np.isnan(self._lost_since), t, self._lost_since), np.nan
        )
        share = float(self._lost.sum()) / float(judged.sum())
        self._hold.update(share >= self._cfg.share, t)
        self._clear.update(share < self._cfg.share * CLEAR_SHARE, t)
        if self._hold.held(t):
            detail = float((now.std(axis=2) >= FLAT).mean())
            self.turned = share >= TURNED_SHARE and detail >= float(self._known.mean()) * TURNED_SHARE
            self.blocked = True
        elif self.blocked and self._clear.held(t):
            self.blocked = self.turned = False
        self.percent = round(100 * share) if self.blocked else 0

    def _start(self, night: bool, view: Grey, t: float) -> None:
        seen = self._normal.get(night)
        if seen is None or t < seen.started:
            self._normal[night] = _Normal(view.copy(), 1, t)
            return
        seen.total += view
        seen.count += 1
        if t - seen.started >= LEARN_SECONDS:
            seen.total = np.asarray(seen.total / seen.count, dtype=np.float32)
            seen.ready, seen.learned_at = True, t
            self._store(t)

    def _follow(self, normal: _Normal, now: Grey, was: Grey, hidden: NDArray[np.bool_], t: float) -> None:
        """Tiles that still look like themselves follow slowly; a small change that stayed is taken over."""
        share = min(1.0, max(0.0, t - normal.learned_at) / FOLLOW_SECONDS)
        normal.learned_at = t
        adopt = t - np.nan_to_num(self._lost_since, nan=t) >= ADOPT_SECONDS
        weight = np.where(adopt, 1.0, np.where(self._lost | hidden, 0.0, share))[:, :, None]
        mixed = (was + weight * (now - was)).reshape(ROWS, COLS, CELL, CELL).swapaxes(1, 2)
        normal.total = np.asarray(mixed.reshape(THUMB[1], THUMB[0]), dtype=np.float32)
        if self._saved_at is None or t - self._saved_at >= SAVE_SECONDS:
            self._store(t)

    def hides(self, polygon: Sequence[Point]) -> bool:
        """Whether this zone is too covered to count in. A zone nobody can judge counts as covered."""
        if not self.blocked:
            return False
        inside = np.array(
            [
                [
                    point_in_polygon(Point(x=(c + 0.5) / COLS, y=(r + 0.5) / ROWS), polygon)
                    for c in range(COLS)
                ]
                for r in range(ROWS)
            ]
        )
        known = inside & self._known
        if not known.any():
            return True
        return float((self._lost & known).sum()) / float(known.sum()) >= ZONE_LOST

    def _load(self) -> None:
        if self._path is None or not self._path.is_file():
            return
        try:
            with np.load(self._path) as kept:
                if int(kept["learn_from"]) != self._cfg.learn_from:
                    return
                for name, night in (("day", False), ("night", True)):
                    if name in kept and kept[name].shape == (THUMB[1], THUMB[0]):
                        self._normal[night] = _Normal(kept[name].astype(np.float32), 1, 0.0, ready=True)
        except (OSError, ValueError, KeyError):
            log.warning("the saved normal view could not be read, it is learned again")

    def _store(self, t: float) -> None:
        self._saved_at = t
        if self._path is None or not self._save:
            return
        views: dict[str, Any] = {"night" if n else "day": v.total for n, v in self._normal.items() if v.ready}
        part = self._path.with_suffix(".part.npz")
        try:
            self._path.parent.mkdir(parents=True, exist_ok=True)
            np.savez_compressed(part, learn_from=np.array(self._cfg.learn_from), **views)
            part.replace(self._path)
        except OSError:
            log.warning("the normal view was not saved, it is learned again after a restart")
