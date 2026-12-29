"""Nothing a client can read names the files, keys or programs behind Sampati (D66)."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

import pytest

from backend.tests.test_languages import LANGUAGES

ROOT = Path(__file__).resolve().parents[2]
SCREENS = ROOT / "frontend" / "src" / "lang"
ALERTS = ROOT / "backend" / "app" / "modules" / "alerts" / "lang"
WORDS = re.compile(
    r"\.env|\bdev\.env\b|go2rtc|postgres|database|openapi|localhost|127\.0\.0\.1|SAMPATI_|\bAPI key\b"
    r"|\btoken\b|\bdocker\b|\bpython\b|traceback|\bvision program\b",
    re.IGNORECASE,
)


def _texts(node: Any, path: str = "") -> list[tuple[str, str]]:
    if isinstance(node, dict):
        return [found for key, value in node.items() for found in _texts(value, f"{path}.{key}")]
    return [(path, node)] if isinstance(node, str) else []


@pytest.mark.parametrize("code", LANGUAGES)
def test_client_text_has_no_technical_words(code: str) -> None:
    files = [SCREENS / f"{code}.json", SCREENS / f"server-{code}.json", ALERTS / f"{code}.json"]
    bad = [
        (file.name, path, text)
        for file in files
        if file.exists()
        for path, text in _texts(json.loads(file.read_text(encoding="utf-8")))
        if WORDS.search(text)
    ]
    assert not bad
