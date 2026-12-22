"""One camera's kit check with a fake model: Unknown, 2-of-3, spacing, reset, staleness, labels."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import numpy as np
import pytest
from numpy.typing import NDArray

from contracts.vision import Box, Point, Track, ZoneDef
from vision.ppe.checker import PpeChecker
from vision.ppe.hub import PpeHub
from vision.ppe.items import BodyArea, PpeItem, PpeSettings
from vision.ppe.prompt import ItemHit, Prompt
from vision.ppe.tests.test_tokenizer import SMALL
from vision.ppe.tokenizer import WordPiece

T0 = datetime(2026, 12, 22, 10, 0, tzinfo=UTC)
HELMET = PpeItem("h", "Helmet", "helmet. hard hat.", BodyArea.HEAD)
ZONE = ZoneDef(
    zone_id="z1",
    name="Line",
    polygon=(Point(x=0.0, y=0.5), Point(x=1.0, y=0.5), Point(x=1.0, y=1.0), Point(x=0.0, y=1.0)),
    camera_ids=("c1",),
    min_people=0,
)
OTHER = ZONE.model_copy(update={"zone_id": "z2"})
INSIDE = Track(track_id=7, box=Box(x1=0.45, y1=0.3, x2=0.55, y2=0.9), confidence=0.9)
IMAGE: NDArray[np.uint8] = np.zeros((100, 200, 3), dtype=np.uint8)
WATCHED = frozenset({"z1"})
ALL: frozenset[str] = frozenset()
WANTS = {"z1": [ALL, frozenset({"h"}), frozenset({"x"})]}


class FakeModel:
    on_cpu = False

    def __init__(self) -> None:
        self.helmet = False
        self.calls = 0

    def detect(self, image: NDArray[np.uint8], prompt: Prompt, min_score: float) -> list[ItemHit]:
        self.calls += 1
        return [ItemHit("h", 0.8, 0.45, 0.12, 0.55, 0.2)] if self.helmet else []


@pytest.fixture
def setup() -> tuple[PpeChecker, PpeHub, FakeModel]:
    model = FakeModel()
    hub = PpeHub(loader=lambda: (model, WordPiece(SMALL)))
    hub.update([HELMET], PpeSettings(check_seconds=5, min_score=0.3, max_people=4))
    return PpeChecker(hub), hub, model


def _check(checker: PpeChecker, hub: PpeHub, seconds: float, tracks: list[Track] | None = None) -> bool:
    started = checker.observe(
        T0 + timedelta(seconds=seconds), IMAGE, tracks or [INSIDE], [ZONE, OTHER], WATCHED
    )
    hub.wait_idle()
    return started


def test_unknown_until_the_first_result(setup: tuple[PpeChecker, PpeHub, FakeModel]) -> None:
    checker, hub, _ = setup
    assert checker.counts(T0, WANTS)["z1"][ALL] is None
    _check(checker, hub, 0)
    assert checker.counts(T0, WANTS)["z1"][ALL] == 0  # one miss is not enough


def test_missing_after_two_checks_and_label_shown(setup: tuple[PpeChecker, PpeHub, FakeModel]) -> None:
    checker, hub, model = setup
    assert _check(checker, hub, 0)
    assert not _check(checker, hub, 2)  # too soon, skipped
    assert _check(checker, hub, 5)
    now = T0 + timedelta(seconds=5)
    assert checker.counts(now, WANTS) == {"z1": {ALL: 1, frozenset({"h"}): 1, frozenset({"x"}): None}}
    assert checker.labels(now) == {7: ["Helmet"]}
    assert model.calls == 2
    model.helmet = True
    _check(checker, hub, 10)
    _check(checker, hub, 15)
    assert checker.counts(T0 + timedelta(seconds=15), WANTS)["z1"][ALL] == 0


def test_reset_makes_it_unknown_and_drops_a_running_result(
    setup: tuple[PpeChecker, PpeHub, FakeModel],
) -> None:
    checker, hub, _ = setup
    _check(checker, hub, 0)
    checker.reset()
    assert checker.counts(T0, WANTS)["z1"][ALL] is None


def test_old_result_is_unknown(setup: tuple[PpeChecker, PpeHub, FakeModel]) -> None:
    checker, hub, _ = setup
    _check(checker, hub, 0)
    assert checker.counts(T0 + timedelta(seconds=16), WANTS)["z1"][ALL] is None
    assert checker.labels(T0 + timedelta(seconds=16)) == {}


def test_nobody_in_the_zone_is_zero_without_running_the_model(
    setup: tuple[PpeChecker, PpeHub, FakeModel],
) -> None:
    checker, hub, model = setup
    outside = Track(track_id=8, box=Box(x1=0.1, y1=0.0, x2=0.2, y2=0.3), confidence=0.9)
    _check(checker, hub, 0, [outside])
    assert checker.counts(T0, WANTS)["z1"][ALL] == 0
    assert model.calls == 0


def test_no_watched_zone_runs_nothing(setup: tuple[PpeChecker, PpeHub, FakeModel]) -> None:
    checker, _hub, model = setup
    assert not checker.observe(T0, IMAGE, [INSIDE], [ZONE], frozenset())
    assert checker.counts(T0, {}) == {}
    assert model.calls == 0


def test_model_that_cannot_load_stays_unknown() -> None:
    def broken() -> tuple[FakeModel, WordPiece]:
        raise OSError("no model")

    hub = PpeHub(loader=broken)
    hub.update([HELMET], PpeSettings())
    checker = PpeChecker(hub)
    _check(checker, hub, 0)
    _check(checker, hub, 5)
    assert checker.counts(T0 + timedelta(seconds=5), WANTS)["z1"][ALL] is None


def test_cpu_spaces_checks_at_least_15_seconds(setup: tuple[PpeChecker, PpeHub, FakeModel]) -> None:
    checker, hub, model = setup
    model.on_cpu = True
    assert _check(checker, hub, 0)
    assert not _check(checker, hub, 5)
    assert _check(checker, hub, 15)
