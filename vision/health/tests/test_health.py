"""Health checker tests on synthetic frames at 1 frame a second."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import numpy as np
import pytest
from numpy.typing import NDArray

from contracts.vision import FrameMeta, HealthReason
from vision.health.checker import HealthChecker
from vision.sources.base import Frame

H, W = 54, 96
BASE = datetime(2026, 1, 1, tzinfo=UTC)
WARM = 70
Img = NDArray[np.uint8]


def at(sec: float) -> datetime:
    return BASE + timedelta(seconds=sec)


def to_frame(grey: NDArray[np.float64], sec: int) -> Frame:
    img = np.clip(grey, 0, 255).astype(np.uint8)
    rgb = np.stack([img, img, img], axis=-1)
    meta = FrameMeta(camera_id="cam", index=sec, ts=at(sec), width=W, height=H)
    return Frame(meta=meta, image=rgb)


def texture(seed: int = 1) -> NDArray[np.float64]:
    return np.random.default_rng(seed).integers(0, 256, (H, W)).astype(np.float64)


def room() -> NDArray[np.float64]:
    """Furniture-like blocks: large edges and plain walls, as a real picture has."""
    rng = np.random.default_rng(7)
    out = np.full((H, W), 120.0)
    for _ in range(40):
        y, x, h, w = rng.integers(0, H - 8), rng.integers(0, W - 12), rng.integers(3, 14), rng.integers(3, 20)
        out[y : y + h, x : x + w] = rng.integers(30, 220)
    return out


def noisy(base: NDArray[np.float64], sec: int) -> NDArray[np.float64]:
    return base + np.random.default_rng(1000 + sec).normal(0, 2, base.shape)


def smooth(a: NDArray[np.float64]) -> NDArray[np.float64]:
    k = np.array([1, 4, 6, 4, 1], dtype=np.float64) / 16
    for _ in range(3):
        a = np.apply_along_axis(lambda v: np.convolve(v, k, mode="same"), 0, a)
        a = np.apply_along_axis(lambda v: np.convolve(v, k, mode="same"), 1, a)
    return a


def warmed(base: NDArray[np.float64] | None = None) -> tuple[HealthChecker, NDArray[np.float64]]:
    base = texture() if base is None else base
    chk = HealthChecker("cam")
    for s in range(WARM):
        chk.observe(to_frame(noisy(base, s), s))
    assert chk.current.healthy
    return chk, base


def reason_after(chk: HealthChecker, frames: list[NDArray[np.float64]], first: int) -> list[object]:
    return [chk.observe(to_frame(g, first + i)).reason for i, g in enumerate(frames)]


def test_noise_stays_healthy() -> None:
    chk, base = warmed()
    for s in range(WARM, WARM + 120):
        assert chk.observe(to_frame(noisy(base, s), s)).healthy


def test_starts_unknown_until_frames() -> None:
    chk = HealthChecker("cam")
    assert chk.current.reason is HealthReason.NO_FRAMES
    assert chk.tick(at(100)).reason is HealthReason.NO_FRAMES


def test_clock_change_is_not_frozen() -> None:
    base = texture()
    chk = HealthChecker("cam")
    for s in range(100):
        g = base.copy()
        g[2:5, 2:8] = 40 + (s * 37) % 200
        chk.observe(to_frame(g, s))
    assert chk.current.healthy


def test_exact_repeat_is_frozen_after_30s() -> None:
    chk, base = warmed()
    still = noisy(base, 5000)
    out = reason_after(chk, [still] * 31, WARM)
    assert out[29] is None
    assert out[30] is HealthReason.FROZEN


def test_dark_after_15s() -> None:
    chk, base = warmed()
    out = reason_after(chk, [noisy(base * 0 + 5, s) for s in range(20)], WARM)
    assert out[14] is None
    assert out[15] is HealthReason.DARK


def test_blur_after_30s() -> None:
    chk, base = warmed()
    soft = smooth(base)
    out = reason_after(chk, [noisy(soft, s) for s in range(35)], WARM)
    assert out[29] is None
    assert out[30] is HealthReason.BLURRED


def test_no_blur_verdict_without_baseline() -> None:
    chk = HealthChecker("cam")
    soft = smooth(texture())
    for s in range(60):
        chk.observe(to_frame(noisy(soft, s), s))
    assert chk.current.healthy


def test_moved_with_learned_reference_after_60s() -> None:
    chk, base = warmed()
    shifted = np.roll(base, 7, axis=1)
    out = reason_after(chk, [noisy(shifted, s) for s in range(65)], WARM)
    assert out[59] is None
    assert out[60] is HealthReason.MOVED


def test_moved_with_set_reference() -> None:
    base = texture()
    chk = HealthChecker("cam")
    chk.set_reference(to_frame(base, 0).image)
    shifted = np.roll(base, 5, axis=0)
    out = reason_after(chk, [noisy(shifted, s) for s in range(70)], 0)
    assert out[-1] is HealthReason.MOVED


def lamp(base: NDArray[np.float64], strength: float) -> NDArray[np.float64]:
    """The same view in another light: darker on one side, a bright pool on the other."""
    across = np.linspace(1.0 - 0.6 * strength, 1.0, W)[None, :]
    y, x = np.mgrid[0:H, 0:W]
    pool = 90 * strength * np.exp(-((x - 70) ** 2 + (y - 35) ** 2) / 200)
    out: NDArray[np.float64] = base * across + pool
    return out


def test_evening_light_is_not_a_moved_camera() -> None:
    chk, base = warmed(room())
    for s in range(WARM, WARM + 3600, 9):  # 50 minutes of dusk, then a lamp that stays on
        strength = min(1.0, (s - WARM) / 3000)
        assert chk.observe(to_frame(noisy(lamp(base, strength), s), s)).healthy, s


def test_a_lamp_switched_on_is_not_a_moved_camera() -> None:
    chk, base = warmed(room())
    out = reason_after(chk, [noisy(lamp(base, 1.0), s) for s in range(90)], WARM)
    assert set(out) == {None}


@pytest.mark.parametrize("turn", [2, 5, 10, 30])
def test_a_knocked_camera_is_moved_in_any_light(turn: int) -> None:
    chk, base = warmed(room())
    for s in range(WARM, WARM + 1800, 9):  # the reference has followed the light before the knock
        chk.observe(to_frame(noisy(lamp(base, (s - WARM) / 1800), s), s))
    assert chk.current.healthy
    knocked = np.roll(lamp(base, 1.0), turn, axis=1)
    out = reason_after(chk, [noisy(knocked, s) for s in range(300)], WARM + 1800)
    assert out[59] is None
    assert set(out[60:]) == {HealthReason.MOVED}  # and it is never taken as the new normal


def test_person_passing_is_not_moved() -> None:
    chk, base = warmed()
    for i in range(20):
        g = noisy(base, WARM + i)
        x = 4 * i
        g[20:32, x : x + 10] = 30
        assert chk.observe(to_frame(g, WARM + i)).healthy


def test_recovery_needs_recover_seconds() -> None:
    chk, base = warmed()
    reason_after(chk, [noisy(base * 0 + 5, s) for s in range(20)], WARM)
    assert chk.current.reason is HealthReason.DARK
    start = WARM + 20
    out = reason_after(chk, [noisy(base, s) for s in range(8)], start)
    assert out[4] is HealthReason.DARK
    assert out[5] is None


def test_no_frames_via_tick() -> None:
    chk, _ = warmed()
    last = WARM - 1
    assert chk.tick(at(last + 10)).healthy
    assert chk.tick(at(last + 11)).reason is HealthReason.NO_FRAMES


def test_priority_no_frames_beats_dark() -> None:
    chk, base = warmed()
    reason_after(chk, [noisy(base * 0 + 5, s) for s in range(20)], WARM)
    assert chk.current.reason is HealthReason.DARK
    assert chk.tick(at(WARM + 60)).reason is HealthReason.NO_FRAMES


def test_priority_dark_beats_frozen() -> None:
    chk, base = warmed()
    dark = base * 0 + 5
    out = reason_after(chk, [dark] * 40, WARM)
    assert out[-1] is HealthReason.DARK


def test_priority_frozen_beats_blurred() -> None:
    chk, base = warmed()
    soft = smooth(base)
    out = reason_after(chk, [soft] * 41, WARM)
    assert out[29] is None
    assert out[40] is HealthReason.FROZEN


@pytest.mark.parametrize("seconds", [1, 9])
def test_short_condition_does_not_trigger(seconds: int) -> None:
    chk, base = warmed()
    reason_after(chk, [noisy(base * 0 + 5, s) for s in range(seconds)], WARM)
    assert chk.current.healthy
