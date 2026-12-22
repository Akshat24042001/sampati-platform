"""Run the safety kit model on every marked training picture and score it (D48). Worker thread."""

from __future__ import annotations

import logging
from collections.abc import Iterable, Sequence
from pathlib import Path

import cv2
import numpy as np
from numpy.typing import NDArray

from contracts.training import CheckResult
from vision.ppe.hub import PpeHub
from vision.ppe.items import PpeItem
from vision.ppe.judge import Crop, in_area
from vision.ppe.prompt import ItemHit
from vision.training.accuracy import LOWEST_LEVEL, ItemPairs, Pair, summarize
from vision.training.cutout import as_crop
from vision.training.reader import MarkedSample

log = logging.getLogger(__name__)

WORN = {"yes": True, "no": False}  # "unsure" (Can't tell) is left out


class CheckError(Exception):
    """A plain message for the Owner."""


def best_scores(hits: Iterable[ItemHit], crop: Crop, items: Sequence[PpeItem]) -> dict[str, float]:
    """Per item: the best score of a box with its centre on the item's body area (0 when none)."""
    by_id = {i.item_id: i for i in items}
    best = {i.item_id: 0.0 for i in items}
    for hit in hits:
        item = by_id.get(hit.item_id)
        if item is not None and in_area(hit, crop, item):
            best[item.item_id] = max(best[item.item_id], hit.score)
    return best


def read_rgb(path: Path) -> NDArray[np.uint8] | None:
    image = cv2.imread(str(path), cv2.IMREAD_COLOR)
    return None if image is None else np.asarray(cv2.cvtColor(image, cv2.COLOR_BGR2RGB), dtype=np.uint8)


def run_check(hub: PpeHub, samples: Sequence[MarkedSample], root: Path) -> CheckResult:
    items = hub.enabled_items
    if not items:
        raise CheckError("Switch on at least one safety kit item first.")
    model = hub.model()
    if model is None:
        raise CheckError("The safety kit model is not available on this computer.")
    detector, tokenizer = model
    prompt = hub.prompt(items, tokenizer)
    pairs: dict[str, list[Pair]] = {i.item_id: [] for i in items}
    read = 0
    for sample in samples:
        wanted = {k: WORN[v] for k, v in sample.labels.items() if v in WORN and k in pairs}
        image = read_rgb(root / sample.path) if wanted else None
        if image is None:
            continue
        read += 1
        crop = as_crop(image, sample.box.cut)
        scores = best_scores(detector.detect(crop.image, prompt, LOWEST_LEVEL), crop, items)
        for item_id, worn in wanted.items():
            pairs[item_id].append((scores[item_id], worn))
    if not read:
        raise CheckError("No marked picture could be read. Mark some pictures with Yes or No first.")
    found = [ItemPairs(i.item_id, i.name, tuple(pairs[i.item_id])) for i in items if pairs[i.item_id]]
    return summarize(found, hub.settings.min_score, read)
