"""Person cut-outs for training pictures (D48): the same padded square the safety kit check uses,
unblurred and not upscaled, plus where the person sits in it. And the way back, for the check."""

from __future__ import annotations

import cv2
import numpy as np
from numpy.typing import NDArray

from contracts.training import Rect
from contracts.vision import Box
from vision.ppe.detector import INPUT_SIZE
from vision.ppe.judge import CROP_PADDING, FILL, Crop


def cut_out(image: NDArray[np.uint8], box: Box) -> tuple[NDArray[np.uint8], Rect]:
    """A square around the person, padded by CROP_PADDING, grey outside the picture."""
    height, width = image.shape[:2]
    bx1, by1, bx2, by2 = box.x1 * width, box.y1 * height, box.x2 * width, box.y2 * height
    side = max(2, round(max(bx2 - bx1, by2 - by1) * (1 + 2 * CROP_PADDING)))
    left = round((bx1 + bx2) / 2 - side / 2)
    top = round((by1 + by2) / 2 - side / 2)
    out = np.full((side, side, 3), FILL, dtype=np.uint8)
    sx1, sy1 = max(0, left), max(0, top)
    sx2, sy2 = min(width, left + side), min(height, top + side)
    if sx2 > sx1 and sy2 > sy1:
        out[sy1 - top : sy2 - top, sx1 - left : sx2 - left] = image[sy1:sy2, sx1:sx2]
    cut = Rect(x1=(bx1 - left) / side, y1=(by1 - top) / side, x2=(bx2 - left) / side, y2=(by2 - top) / side)
    return out, cut


def as_crop(image: NDArray[np.uint8], cut: Rect) -> Crop:
    """A saved cut-out (or an uploaded picture) as the kit model's crop: padded to a square with grey,
    upscaled to the model size when smaller, the person box moved along."""
    height, width = image.shape[:2]
    side = max(height, width)
    left, top = (side - width) // 2, (side - height) // 2
    square = np.full((side, side, 3), FILL, dtype=np.uint8)
    square[top : top + height, left : left + width] = image
    if side < INPUT_SIZE:
        square = np.asarray(
            cv2.resize(square, (INPUT_SIZE, INPUT_SIZE), interpolation=cv2.INTER_CUBIC), dtype=np.uint8
        )

    def x(v: float) -> float:
        return float((left + v * width) / side)

    def y(v: float) -> float:
        return float((top + v * height) / side)

    return Crop(square, x(cut.x1), y(cut.y1), x(cut.x2), y(cut.y2))
