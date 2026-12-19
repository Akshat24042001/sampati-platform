"""Head blur for snapshots (blueprint 1.2 rule 5, 9). Only a blurred copy is ever saved."""

from __future__ import annotations

from collections.abc import Sequence
from pathlib import Path
from typing import Any

import cv2
import numpy as np
from numpy.typing import NDArray

from contracts.vision import Box

# The head is taken as the top part of the person box (blueprint 9: "test at each camera angle").
HEAD_FRACTION = 0.25
# The head area is cut into this many blocks across and down, so no face detail survives.
BLUR_BLOCKS = 4
JPEG_QUALITY = 85


def head_region(
    box: Box, width: int, height: int, fraction: float = HEAD_FRACTION
) -> tuple[int, int, int, int]:
    """Pixel (x1, y1, x2, y2) of the top `fraction` of the box, inside the frame, at least 1 pixel."""
    x1 = max(0, min(width - 1, int(box.x1 * width)))
    x2 = max(x1 + 1, min(width, round(box.x2 * width)))
    y1 = max(0, min(height - 1, int(box.y1 * height)))
    y2 = max(y1 + 1, min(height, round((box.y1 + (box.y2 - box.y1) * fraction) * height)))
    return x1, y1, x2, y2


def blur_heads(
    image: NDArray[np.uint8], boxes: Sequence[Box], fraction: float = HEAD_FRACTION
) -> NDArray[np.uint8]:
    """A copy of the image with the head area of every box reduced to a few flat blocks."""
    out = image.copy()
    height, width = out.shape[:2]
    for box in boxes:
        x1, y1, x2, y2 = head_region(box, width, height, fraction)
        region = out[y1:y2, x1:x2]
        small = cv2.resize(region, (BLUR_BLOCKS, BLUR_BLOCKS), interpolation=cv2.INTER_AREA)
        out[y1:y2, x1:x2] = cv2.resize(small, (x2 - x1, y2 - y1), interpolation=cv2.INTER_NEAREST)
    return out


def save_jpeg(image: NDArray[np.uint8], path: Path) -> None:
    """Write an RGB image as JPEG, making the folders first."""
    path.parent.mkdir(parents=True, exist_ok=True)
    params: list[Any] = [cv2.IMWRITE_JPEG_QUALITY, JPEG_QUALITY]
    ok, encoded = cv2.imencode(".jpg", cv2.cvtColor(image, cv2.COLOR_RGB2BGR), params)
    if not ok:
        raise OSError("could not encode the snapshot")
    path.write_bytes(encoded.tobytes())
