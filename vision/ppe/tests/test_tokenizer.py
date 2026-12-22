"""WordPiece tokenizer against the BERT uncased vocab ids the pinned model was trained with."""

from __future__ import annotations

import pytest

from vision.ppe.detector import VOCAB_FILE
from vision.ppe.items import BodyArea, PpeItem
from vision.ppe.prompt import build_prompt
from vision.ppe.tokenizer import WordPiece, basic_split

# The ids of the real vocab.txt for these words, so the test runs without the model download.
SMALL = {
    "[PAD]": 0,
    "[UNK]": 100,
    "[CLS]": 101,
    "[SEP]": 102,
    ".": 1012,
    "safety": 3808,
    "hard": 2524,
    "hat": 6045,
    "helmet": 10412,
    "vest": 17447,
    "go": 2175,
    "##ggles": 24989,
}


def test_known_prompt_gives_the_bert_ids() -> None:
    assert WordPiece(SMALL).encode("helmet. safety vest.") == [101, 10412, 1012, 3808, 17447, 1012, 102]


def test_case_and_word_pieces() -> None:
    tok = WordPiece(SMALL)
    assert tok.encode("Goggles") == [101, 2175, 24989, 102]
    assert tok.encode("zzz") == [101, 100, 102]


def test_basic_split_lowercases_drops_accents_and_splits_punctuation() -> None:
    assert basic_split("Hi-Vis Café, ok.") == ["hi", "-", "vis", "cafe", ",", "ok", "."]


def test_prompt_spans_point_at_each_phrase() -> None:
    items = [
        PpeItem("h", "Helmet", "helmet. hard hat.", BodyArea.HEAD),
        PpeItem("v", "Safety vest", "safety vest", BodyArea.TORSO),
    ]
    prompt = build_prompt(items, WordPiece(SMALL))
    assert prompt.ids == (101, 10412, 1012, 2524, 6045, 1012, 3808, 17447, 1012, 102)
    assert prompt.spans == (("h", (1,)), ("h", (3, 4)), ("v", (6, 7)))
    assert prompt.item_ids == ("h", "v")


@pytest.mark.skipif(not VOCAB_FILE.is_file(), reason="model files not downloaded")
def test_real_vocab_matches() -> None:
    tok = WordPiece.from_file(VOCAB_FILE)
    assert tok.encode("helmet. safety vest.") == [101, 10412, 1012, 3808, 17447, 1012, 102]
    assert tok.encode("goggles. gloves.") == [101, 2175, 24989, 1012, 11875, 1012, 102]
