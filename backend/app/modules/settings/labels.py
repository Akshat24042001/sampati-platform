"""English label and help text for every key. Other languages add a file next to en.json."""

from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path

LANG_DIR = Path(__file__).parent / "lang"


@lru_cache
def load(language: str = "en") -> dict[str, dict[str, str]]:
    data: dict[str, dict[str, str]] = json.loads((LANG_DIR / f"{language}.json").read_text("utf-8"))
    return data
