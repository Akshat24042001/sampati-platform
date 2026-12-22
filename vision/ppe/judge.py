"""Person crops, body areas and the present or missing decision per item, plus a short memory per track.

Nothing here is stored: the memory lives only while the track is seen in a watched zone (D34).
"""

from __future__ import annotations

from collections import deque
from collections.abc import Iterable, Sequence
from dataclasses import dataclass

import cv2
import numpy as np
from numpy.typing import NDArray

from contracts.vision import Box
from vision.ppe.detector import INPUT_SIZE
from vision.ppe.items import AREA_BANDS, PpeItem
from vision.ppe.prompt import ItemHit

CROP_PADDING = 0.15  # of the person box height, on every side, so a helmet top or boots are not cut
FILL = 114  # grey for crop parts outside the picture
MEMORY_CHECKS = 3  # missing only when missing in at least MISSING_CHECKS of the last MEMORY_CHECKS
MISSING_CHECKS = 2


@dataclass(frozen=True)
class Crop:
    image: NDArray[np.uint8]
    # The person box inside the crop, as fractions of the crop.
    x1: float
    y1: float
    x2: float
    y2: float


def person_crop(image: NDArray[np.uint8], box: Box) -> Crop:
    """A square crop around the person (padded, grey outside the picture), upscaled to the model size
    when smaller, so the model sees the person large and unstretched."""
    height, width = image.shape[:2]
    bx1, by1, bx2, by2 = box.x1 * width, box.y1 * height, box.x2 * width, box.y2 * height
    side = max(bx2 - bx1, by2 - by1) * (1 + 2 * CROP_PADDING)
    side_px = max(2, round(side))
    left = round((bx1 + bx2) / 2 - side_px / 2)
    top = round((by1 + by2) / 2 - side_px / 2)
    crop = np.full((side_px, side_px, 3), FILL, dtype=np.uint8)
    sx1, sy1 = max(0, left), max(0, top)
    sx2, sy2 = min(width, left + side_px), min(height, top + side_px)
    if sx2 > sx1 and sy2 > sy1:
        crop[sy1 - top : sy2 - top, sx1 - left : sx2 - left] = image[sy1:sy2, sx1:sx2]
    if side_px < INPUT_SIZE:
        crop = np.asarray(
            cv2.resize(crop, (INPUT_SIZE, INPUT_SIZE), interpolation=cv2.INTER_CUBIC), dtype=np.uint8
        )
    return Crop(
        crop,
        (bx1 - left) / side_px,
        (by1 - top) / side_px,
        (bx2 - left) / side_px,
        (by2 - top) / side_px,
    )


def in_area(hit: ItemHit, crop: Crop, item: PpeItem) -> bool:
    """The hit's centre lies on the item's body area of the person (head, torso, feet, or anywhere)."""
    top, bottom = AREA_BANDS[item.area]
    tall = crop.y2 - crop.y1
    cx, cy = (hit.x1 + hit.x2) / 2, (hit.y1 + hit.y2) / 2
    return crop.x1 <= cx <= crop.x2 and crop.y1 + top * tall <= cy <= crop.y1 + bottom * tall


def present_items(
    hits: Iterable[ItemHit], crop: Crop, items: Sequence[PpeItem], min_score: float
) -> dict[str, bool]:
    """Per item: True when a box for it scores at least `min_score` on its body area."""
    by_id = {i.item_id: i for i in items}
    found = {i.item_id: False for i in items}
    for hit in hits:
        item = by_id.get(hit.item_id)
        if item is not None and hit.score >= min_score and in_area(hit, crop, item):
            found[item.item_id] = True
    return found


class KitMemory:
    """Last few results per track and item, in memory only. A track not in the latest check is forgotten."""

    def __init__(self) -> None:
        self._seen: dict[int, dict[str, deque[bool]]] = {}

    def update(self, results: dict[int, dict[str, bool]]) -> None:
        """`results`: track id -> item id -> present. Tracks left out are forgotten."""
        self._seen = {t: self._seen.get(t, {}) for t in results}
        for track_id, items in results.items():
            memory = self._seen[track_id]
            for item_id, present in items.items():
                memory.setdefault(item_id, deque(maxlen=MEMORY_CHECKS)).append(not present)

    def missing(self, track_id: int, item_id: str) -> bool:
        history = self._seen.get(track_id, {}).get(item_id)
        return history is not None and sum(history) >= MISSING_CHECKS

    def clear(self) -> None:
        self._seen = {}
