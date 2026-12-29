"""Something in front of the camera (D70)."""

from __future__ import annotations

from pathlib import Path

import numpy as np
from numpy.typing import NDArray

from contracts.vision import Box, Point
from vision.health.blocked import BlockedConfig, BlockedWatch

Image = NDArray[np.uint8]
LEFT = [Point(x=0.0, y=0.0), Point(x=0.4, y=0.0), Point(x=0.4, y=1.0), Point(x=0.0, y=1.0)]
RIGHT = [Point(x=0.65, y=0.0), Point(x=1.0, y=0.0), Point(x=1.0, y=1.0), Point(x=0.65, y=1.0)]


def scene(seed: int = 1, *, night: bool = False) -> Image:
    """A picture full of shapes, the same one for the same seed."""
    rng = np.random.default_rng(seed)
    small = rng.integers(20, 235, size=(36, 64, 3), dtype=np.uint8)
    if night:
        small = np.repeat(small.mean(axis=2, keepdims=True).astype(np.uint8), 3, axis=2)
    return np.repeat(np.repeat(small, 10, axis=0), 10, axis=1)


def covered(image: Image, share: float, shade: int = 90) -> Image:
    out = image.copy()
    out[:, : int(out.shape[1] * share)] = shade
    return out


def run(
    watch: BlockedWatch,
    image: Image,
    start: float,
    seconds: int,
    people: tuple[Box, ...] = (),
    *,
    learn: bool = True,
    every: int = 1,
) -> float:
    for i in range(0, seconds, every):
        watch.observe(image, start + i, people, learn=learn)
    return start + seconds


def learned(config: BlockedConfig | None = None, path: Path | None = None) -> tuple[BlockedWatch, float]:
    watch = BlockedWatch(config or BlockedConfig(), path)
    return watch, run(watch, scene(), 1000.0, 90)


def test_a_covered_half_is_blocked_only_after_the_wait() -> None:
    watch, t = learned()
    t = run(watch, covered(scene(), 0.6), t, 50)
    assert not watch.blocked
    run(watch, covered(scene(), 0.6), t, 20)
    assert watch.blocked and not watch.turned
    assert 50 <= watch.percent <= 70


def test_only_zones_behind_the_blocker_are_hidden() -> None:
    watch, t = learned()
    run(watch, covered(scene(), 0.5), t, 70)
    assert watch.hides(LEFT)
    assert not watch.hides(RIGHT)


def test_it_clears_when_the_blocker_goes() -> None:
    watch, t = learned()
    t = run(watch, covered(scene(), 0.6), t, 70)
    assert watch.blocked
    run(watch, scene(), t, 15)
    assert not watch.blocked and watch.percent == 0
    assert not watch.hides(LEFT)


def test_a_small_thing_is_not_a_blocker() -> None:
    watch, t = learned()
    run(watch, covered(scene(), 0.15), t, 300)
    assert not watch.blocked


def test_a_change_of_light_is_not_a_blocker() -> None:
    watch, t = learned()
    dim = (scene().astype(np.float32) * 0.5 + 10).astype(np.uint8)
    run(watch, dim, t, 200)
    assert not watch.blocked


def test_a_person_close_to_the_camera_is_not_a_blocker() -> None:
    watch, t = learned()
    run(watch, covered(scene(), 0.5), t, 200, (Box(x1=0.0, y1=0.0, x2=0.5, y2=1.0),))
    assert not watch.blocked


def test_night_vision_has_its_own_normal_view() -> None:
    watch, t = learned()
    t = run(watch, scene(night=True), t, 120)
    assert not watch.blocked
    run(watch, covered(scene(night=True), 0.6), t, 70)
    assert watch.blocked


def test_a_grey_cover_is_not_taken_for_night_vision() -> None:
    for share in (0.7, 0.95, 1.0):
        watch, t = learned()
        run(watch, covered(scene(), share, shade=15), t, 200)
        assert watch.blocked and not watch.turned, share


def test_a_turned_camera_is_not_called_blocked() -> None:
    watch, t = learned()
    run(watch, scene(seed=9), t, 70)
    assert watch.blocked and watch.turned


def test_a_blocker_is_never_learned_as_normal() -> None:
    watch, t = learned()
    run(watch, covered(scene(), 0.6), t, 3 * 3600, every=10)
    assert watch.blocked


def test_a_blocker_already_there_after_a_restart_is_found(tmp_path: Path) -> None:
    path = tmp_path / "views" / "cam.npz"
    learned(path=path)
    assert path.is_file()
    again = BlockedWatch(BlockedConfig(), path)
    run(again, covered(scene(), 0.6), 5000.0, 70)
    assert again.blocked


def test_the_new_normal_view_is_learned_when_a_person_says_so(tmp_path: Path) -> None:
    path = tmp_path / "cam.npz"
    watch, t = learned(path=path)
    now = covered(scene(), 0.6)
    t = run(watch, now, t, 70)
    assert watch.blocked
    fresh = BlockedConfig(learn_from=int(t))
    assert watch.replace_config(fresh)
    assert not watch.blocked
    run(watch, now, t, 200)
    assert not watch.blocked
    assert not BlockedWatch(BlockedConfig(learn_from=int(t) + 1), path)._normal


def test_switched_off_says_nothing() -> None:
    watch, t = learned()
    t = run(watch, covered(scene(), 0.6), t, 70)
    watch.replace_config(BlockedConfig(enabled=False))
    run(watch, covered(scene(), 0.6), t, 70)
    assert not watch.blocked and not watch.hides(LEFT)


def test_a_picture_in_doubt_can_block_but_is_not_learned() -> None:
    watch = BlockedWatch(BlockedConfig())
    run(watch, scene(), 1000.0, 90, learn=False)
    assert not watch._normal
    watch, t = learned()
    run(watch, covered(scene(), 0.95), t, 70, learn=False)
    assert watch.blocked


def test_a_damaged_file_is_learned_again(tmp_path: Path) -> None:
    path = tmp_path / "cam.npz"
    path.write_bytes(b"not a file")
    watch, _ = learned(path=path)
    assert watch._normal
