"""Label and help text for every key. English is complete; other languages add a file next to en.json."""

from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path

LANG_DIR = Path(__file__).parent / "lang"


@lru_cache
def load(language: str = "en") -> dict[str, dict[str, str]]:
    """One language over English, so a language without a file, or a new key, reads in English."""
    data: dict[str, dict[str, str]] = json.loads((LANG_DIR / "en.json").read_text("utf-8"))
    own = LANG_DIR / f"{language}.json"
    return {**data, **json.loads(own.read_text("utf-8"))} if own.is_file() else data
