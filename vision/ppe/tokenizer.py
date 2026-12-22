"""BERT WordPiece tokenizer (uncased) for the Grounding DINO text input. No `tokenizers` or torch needed.

Same steps as the BERT basic tokenizer: lowercase, strip accents, split on spaces and punctuation, then
greedy longest-match word pieces with the `##` prefix. Output is `[CLS] ... [SEP]`.
"""

from __future__ import annotations

import unicodedata
from pathlib import Path

CLS = "[CLS]"
SEP = "[SEP]"
UNK = "[UNK]"
PIECE_PREFIX = "##"
MAX_WORD_CHARS = 100  # BERT's limit: a longer word becomes [UNK]


def _is_punctuation(char: str) -> bool:
    code = ord(char)
    if 33 <= code <= 47 or 58 <= code <= 64 or 91 <= code <= 96 or 123 <= code <= 126:
        return True
    return unicodedata.category(char).startswith("P")


def basic_split(text: str) -> list[str]:
    """Lowercase, drop accents and control characters, split on spaces and around punctuation."""
    text = unicodedata.normalize("NFD", text.lower())
    words: list[str] = []
    current: list[str] = []
    for char in text:
        if unicodedata.category(char) == "Mn":
            continue
        if char.isspace() or _is_punctuation(char):
            if current:
                words.append("".join(current))
                current = []
            if _is_punctuation(char):
                words.append(char)
            continue
        if unicodedata.category(char).startswith("C"):
            continue
        current.append(char)
    if current:
        words.append("".join(current))
    return words


class WordPiece:
    def __init__(self, vocab: dict[str, int]) -> None:
        self.vocab = vocab
        self.cls_id = vocab[CLS]
        self.sep_id = vocab[SEP]
        self.unk_id = vocab[UNK]

    @classmethod
    def from_file(cls, path: Path) -> WordPiece:
        lines = path.read_text(encoding="utf-8").splitlines()
        return cls({word: index for index, word in enumerate(lines)})

    def word_ids(self, word: str) -> list[int]:
        """Greedy longest match from the left; a word that cannot be split is one [UNK]."""
        if len(word) > MAX_WORD_CHARS:
            return [self.unk_id]
        ids: list[int] = []
        start = 0
        while start < len(word):
            end = len(word)
            found: int | None = None
            while start < end:
                piece = word[start:end] if start == 0 else PIECE_PREFIX + word[start:end]
                if piece in self.vocab:
                    found = self.vocab[piece]
                    break
                end -= 1
            if found is None:
                return [self.unk_id]
            ids.append(found)
            start = end
        return ids

    def encode(self, text: str) -> list[int]:
        ids = [self.cls_id]
        for word in basic_split(text):
            ids.extend(self.word_ids(word))
        ids.append(self.sep_id)
        return ids
