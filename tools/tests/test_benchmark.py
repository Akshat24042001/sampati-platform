"""Stats helpers of the benchmark tool."""

from __future__ import annotations

import pytest

from tools.benchmark import cameras_that_fit, median, p95


def test_median_and_p95() -> None:
    values = [float(v) for v in range(1, 101)]
    assert median(values) == 50.5
    assert p95(values) == 95.0
    assert p95([3.0]) == 3.0


def test_p95_needs_values() -> None:
    with pytest.raises(ValueError):
        p95([])


def test_cameras_that_fit() -> None:
    assert cameras_that_fit(0.5, 20.0, 12, 5) == (24, 10)
    assert cameras_that_fit(0.0, 0.0, 12, 5) == (0, 0)
