"""Head blur: the head area changes, everything else stays exactly as it was."""

from __future__ import annotations

from pathlib import Path

import numpy as np

from contracts.vision import Box
from vision.blur import blur_heads, head_region, save_jpeg


def _noise() -> np.ndarray:
    return np.random.default_rng(1).integers(0, 256, size=(100, 200, 3), dtype=np.uint8)


def test_head_area_changes_and_rest_is_untouched(tmp_path: Path) -> None:
    image = _noise()
    box = Box(x1=0.25, y1=0.2, x2=0.5, y2=0.9)
    out = blur_heads(image, [box])
    x1, y1, x2, y2 = head_region(box, 200, 100)
    assert (y1, y2) == (20, 38) and (x1, x2) == (50, 100)  # top quarter of the box
    assert not np.array_equal(out[y1:y2, x1:x2], image[y1:y2, x1:x2])
    mask = np.ones(image.shape[:2], dtype=bool)
    mask[y1:y2, x1:x2] = False
    assert np.array_equal(out[mask], image[mask])
    assert not np.shares_memory(out, image)
    # No detail is left in the head area: only a few flat blocks.
    assert len({tuple(p) for p in out[y1:y2, x1:x2].reshape(-1, 3)}) <= 16
    save_jpeg(out, tmp_path / "a" / "b.jpg")
    assert (tmp_path / "a" / "b.jpg").stat().st_size > 0


def test_box_at_the_frame_edge_stays_inside() -> None:
    image = _noise()
    out = blur_heads(image, [Box(x1=0.9, y1=0.95, x2=1.0, y2=1.0)])
    assert out.shape == image.shape
