"""Text prompt for the open-vocabulary model and the scoring of its outputs per kit item.

An item's detector words are phrases ended by a full stop ("helmet. hard hat."). All phrases of the
items being checked go into one prompt. A box's score for an item is the best score of any token of
any of that item's phrases (the Grounding DINO way of reading phrase logits).
"""

from __future__ import annotations

import logging
from collections.abc import Sequence
from dataclasses import dataclass

import numpy as np
from numpy.typing import NDArray

from vision.ppe.items import PpeItem
from vision.ppe.tokenizer import WordPiece

log = logging.getLogger(__name__)

MAX_TOKENS = 256  # config.json max_text_len of the pinned model
PHRASE_END = "."


@dataclass(frozen=True)
class Prompt:
    ids: tuple[int, ...]
    # One entry per phrase: the item id and the token positions of that phrase.
    spans: tuple[tuple[str, tuple[int, ...]], ...]

    @property
    def item_ids(self) -> tuple[str, ...]:
        return tuple(dict.fromkeys(item for item, _ in self.spans))


@dataclass(frozen=True)
class ItemHit:
    """One model box for one item. Box corners are fractions of the image the model saw."""

    item_id: str
    score: float
    x1: float
    y1: float
    x2: float
    y2: float


def phrases(words: str) -> list[str]:
    return [p.strip() for p in words.split(PHRASE_END) if p.strip()]


def build_prompt(items: Sequence[PpeItem], tokenizer: WordPiece) -> Prompt:
    """Token ids `[CLS] phrase . phrase . ... [SEP]` and each phrase's token span.

    Phrases that do not fit in the model's text length are left out (and logged).
    """
    ids = [tokenizer.cls_id]
    dot = tokenizer.vocab[PHRASE_END]
    spans: list[tuple[str, tuple[int, ...]]] = []
    for item in items:
        for phrase in phrases(item.words):
            piece = tokenizer.encode(phrase)[1:-1]
            if not piece:
                continue
            if len(ids) + len(piece) + 2 > MAX_TOKENS:
                log.warning("safety kit prompt too long, phrase of %s left out", item.name)
                continue
            spans.append((item.item_id, tuple(range(len(ids), len(ids) + len(piece)))))
            ids.extend(piece)
            ids.append(dot)
    ids.append(tokenizer.sep_id)
    return Prompt(tuple(ids), tuple(spans))


def _sigmoid(values: NDArray[np.float32]) -> NDArray[np.float64]:
    return np.asarray(1.0 / (1.0 + np.exp(-values.astype(np.float64))), dtype=np.float64)


def score_items(
    logits: NDArray[np.float32], boxes: NDArray[np.float32], prompt: Prompt, min_score: float
) -> list[ItemHit]:
    """Boxes scoring at least `min_score` for an item. `logits` is Q x T, `boxes` Q x 4 (cx, cy, w, h)."""
    probs = _sigmoid(logits)
    per_item: dict[str, NDArray[np.float64]] = {}
    for item_id, span in prompt.spans:
        best = probs[:, list(span)].max(axis=1)
        per_item[item_id] = np.maximum(per_item[item_id], best) if item_id in per_item else best
    hits: list[ItemHit] = []
    for item_id, scores in per_item.items():
        for query in np.flatnonzero(scores >= min_score):
            cx, cy, w, h = (float(v) for v in boxes[query])
            x1, y1 = max(0.0, cx - w / 2), max(0.0, cy - h / 2)
            x2, y2 = min(1.0, cx + w / 2), min(1.0, cy + h / 2)
            if x2 > x1 and y2 > y1:
                hits.append(ItemHit(item_id, float(scores[query]), x1, y1, x2, y2))
    hits.sort(key=lambda h: h.score, reverse=True)
    return hits
