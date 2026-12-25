"""The fast thumbnail gives the same values as the plain sum it replaced."""

from __future__ import annotations

import numpy as np
import pytest

from vision.health.checks import _LUMA, _shrink, grey_thumb


@pytest.mark.parametrize("shape", [(1080, 1920), (1083, 1917), (360, 640), (54, 96), (40, 80)])
def test_thumbnail_is_the_area_average_of_the_grey_picture(shape: tuple[int, int]) -> None:
    image = np.random.default_rng(3).integers(0, 256, (*shape, 3), dtype=np.uint8)
    plain = _shrink(_shrink(np.asarray(image.astype(np.float32) @ _LUMA, dtype=np.float32), 54, 0), 96, 1)
    fast = grey_thumb(image, (96, 54))
    assert fast.shape == (54, 96) and fast.dtype == np.float32
    assert float(np.abs(fast - plain).max()) < 0.001  # of 255; the lowest limit is 0.5
