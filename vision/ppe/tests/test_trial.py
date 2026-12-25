"""Admin "Test now" with fakes: a numbered result naming no one, a picture written, watched zones."""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pytest
from numpy.typing import NDArray

from contracts.rules import Compare, RuleDef, Severity
from contracts.vision import Box, Detection, Thing
from vision.ppe.hub import PpeHub
from vision.ppe.tests.test_checker import HELMET, FakeModel
from vision.ppe.tests.test_tokenizer import SMALL
from vision.ppe.tokenizer import WordPiece
from vision.ppe.trial import TrialError, run_trial
from vision.ppe.watch import kit_wants


class FakePeople:
    provider = "fake"

    def detect(self, image: NDArray[np.uint8]) -> list[Detection]:
        return [Detection(box=Box(x1=0.4, y1=0.2, x2=0.6, y2=0.9), confidence=0.9)]

    def detect_things(self, image: NDArray[np.uint8]) -> tuple[list[Detection], list[Thing]]:
        return self.detect(image), []


def _hub(model: FakeModel) -> PpeHub:
    hub = PpeHub(loader=lambda: (model, WordPiece(SMALL)))
    hub.update([HELMET], hub.settings)
    return hub


def test_trial_writes_a_picture_and_numbers_people(tmp_path: Path) -> None:
    model = FakeModel()
    model.helmet = True
    out = tmp_path / "t.jpg"
    image = np.full((120, 160, 3), 90, dtype=np.uint8)
    result = run_trial(_hub(model), FakePeople(), image, [HELMET], out)
    assert result == {"people": [{"number": 1, "items": {"h": True}}]}
    assert out.is_file() and out.stat().st_size > 0


def test_trial_needs_an_item(tmp_path: Path) -> None:
    with pytest.raises(TrialError):
        run_trial(_hub(FakeModel()), FakePeople(), np.zeros((10, 10, 3), np.uint8), [], tmp_path / "t.jpg")


def test_only_kit_rules_mark_zones_and_item_sets() -> None:
    def rule(measure: str, zone: str) -> RuleDef:
        return RuleDef(
            rule_id="r",
            version=1,
            name="n",
            measure=measure,
            zone_ids=(zone,),
            compare=Compare.GT,
            value=0,
            for_seconds=0,
            severity=Severity.LOW,
            cooldown_seconds=0,
        )

    kit = rule("people_missing_ppe", "a").model_copy(update={"items": ("h",)})
    rules = [kit, rule("people_missing_ppe", "a"), rule("people_in_zone", "b")]
    assert kit_wants(rules) == {"a": frozenset({frozenset({"h"}), frozenset()})}
