"""Scoring per phrase, body areas and the 2-of-3 memory, with made-up model outputs."""

from __future__ import annotations

import numpy as np

from contracts.vision import Box
from vision.ppe.items import BodyArea, PpeItem
from vision.ppe.judge import Crop, KitMemory, person_crop, present_items
from vision.ppe.prompt import ItemHit, Prompt, score_items

HELMET = PpeItem("h", "Helmet", "helmet.", BodyArea.HEAD)
VEST = PpeItem("v", "Safety vest", "safety vest.", BodyArea.TORSO)
SHOES = PpeItem("s", "Safety shoes", "safety shoes.", BodyArea.FEET)
GLOVES = PpeItem("g", "Gloves", "gloves.", BodyArea.HANDS)
# Person fills the middle of the crop: x 0.3 to 0.7, y 0.1 to 0.9.
CROP = Crop(np.zeros((8, 8, 3), dtype=np.uint8), 0.3, 0.1, 0.7, 0.9)


def _logit(p: float) -> float:
    return float(np.log(p / (1 - p)))


def test_item_score_is_the_best_token_of_its_phrases() -> None:
    prompt = Prompt(ids=(101, 1, 2, 9, 3, 9, 102), spans=(("h", (1, 2)), ("h", (4,))))
    logits = np.full((2, 256), _logit(0.01), dtype=np.float32)
    logits[0, 2] = _logit(0.6)  # second token of the first phrase
    logits[1, 4] = _logit(0.2)  # below the bar
    boxes = np.array([[0.5, 0.2, 0.2, 0.1], [0.5, 0.5, 0.2, 0.2]], dtype=np.float32)
    hits = score_items(logits, boxes, prompt, 0.3)
    assert len(hits) == 1
    assert hits[0].item_id == "h"
    assert abs(hits[0].score - 0.6) < 1e-6
    assert (round(hits[0].x1, 3), round(hits[0].y1, 3)) == (0.4, 0.15)


def _hit(item: str, cx: float, cy: float, score: float = 0.5) -> ItemHit:
    return ItemHit(item, score, cx - 0.02, cy - 0.02, cx + 0.02, cy + 0.02)


def test_an_item_counts_only_on_its_body_area() -> None:
    items = [HELMET, VEST, SHOES, GLOVES]
    on_head = [_hit("h", 0.5, 0.15), _hit("v", 0.5, 0.5), _hit("s", 0.5, 0.88), _hit("g", 0.35, 0.6)]
    assert present_items(on_head, CROP, items, 0.3) == {"h": True, "v": True, "s": True, "g": True}
    wrong = [_hit("h", 0.5, 0.8), _hit("v", 0.5, 0.85), _hit("s", 0.5, 0.2), _hit("g", 0.9, 0.5)]
    assert present_items(wrong, CROP, items, 0.3) == {"h": False, "v": False, "s": False, "g": False}


def test_a_weak_box_does_not_count() -> None:
    assert present_items([_hit("h", 0.5, 0.15, 0.2)], CROP, [HELMET], 0.3) == {"h": False}


def test_missing_needs_two_of_the_last_three_checks() -> None:
    memory = KitMemory()
    memory.update({1: {"h": False}})
    assert not memory.missing(1, "h")
    memory.update({1: {"h": True}})
    assert not memory.missing(1, "h")
    memory.update({1: {"h": False}})
    assert memory.missing(1, "h")
    memory.update({1: {"h": True}})
    memory.update({1: {"h": True}})
    assert not memory.missing(1, "h")


def test_a_track_that_leaves_is_forgotten() -> None:
    memory = KitMemory()
    memory.update({1: {"h": False}})
    memory.update({1: {"h": False}})
    assert memory.missing(1, "h")
    memory.update({2: {"h": True}})
    memory.update({1: {"h": False}})
    assert not memory.missing(1, "h")


def test_crop_is_square_upscaled_and_keeps_the_person_box() -> None:
    image = np.zeros((100, 200, 3), dtype=np.uint8)
    crop = person_crop(image, Box(x1=0.45, y1=0.2, x2=0.55, y2=0.6))
    assert crop.image.shape == (800, 800, 3)
    assert abs((crop.y2 - crop.y1) - 1 / 1.3) < 0.02
    assert abs((crop.x1 + crop.x2) / 2 - 0.5) < 0.02
