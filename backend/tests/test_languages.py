"""The chosen language reaches the sign in page and the Telegram text (D61)."""

from __future__ import annotations

import ast
import json
import re
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from backend.app.core import registry
from backend.app.modules.alerts import messages
from backend.app.modules.settings import labels

ROOT = Path(__file__).resolve().parents[2]
SCREEN = ROOT / "frontend" / "src" / "lang"
LANGUAGES = registry.REGISTRY["look.language"].choices
AT = datetime(2026, 12, 25, 9, 0, tzinfo=UTC)
OTHERS = [c for c in LANGUAGES if c != "en"]
LETTERS = {
    "hi": "\u0900-\u097f", "mr": "\u0900-\u097f", "bn": "\u0980-\u09ff", "as": "\u0980-\u09ff",
    "pa": "\u0a00-\u0a7f", "gu": "\u0a80-\u0aff", "or": "\u0b00-\u0b7f", "ta": "\u0b80-\u0bff",
    "te": "\u0c00-\u0c7f", "kn": "\u0c80-\u0cff", "ml": "\u0d00-\u0d7f",
}  # fmt: skip
# Product names, codes and units that stay in English letters in some languages.
SAME_AS_ENGLISH_LIMIT = 20


def _flat(node: dict[str, object], prefix: str = "") -> dict[str, str]:
    out: dict[str, str] = {}
    for key, value in node.items():
        if isinstance(value, dict):
            out.update(_flat(value, f"{prefix}{key}."))
        else:
            out[f"{prefix}{key}"] = str(value)
    return out


def _holes(text: str) -> list[str]:
    return sorted(set(re.findall(r"\{\w+\}|%\w", text)))


def _load(folder: Path, code: str) -> dict[str, str]:
    return _flat(json.loads((folder / f"{code}.json").read_text(encoding="utf-8")))


def _all_text(code: str) -> dict[str, str]:
    """Everything a person can read in this language: screens, alerts, settings and server messages."""
    out = {f"screen {k}": v for k, v in _load(SCREEN, code).items()}
    out |= {f"alert {k}": v for k, v in _load(messages.LANG_DIR, code).items()}
    out |= {f"setting {k}": v for k, v in _load(labels.LANG_DIR, code).items()}
    server = SCREEN / f"server-{code}.json"
    return out | ({f"server {k}": v for k, v in _load_flat_file(server).items()} if server.is_file() else {})


@pytest.mark.parametrize("code", OTHERS)
def test_screens_and_settings_are_complete_with_the_same_holes(code: str) -> None:
    for folder in (SCREEN, labels.LANG_DIR):
        english, other = _load(folder, "en"), _load(folder, code)
        assert set(other) == set(english)
        for key, text in other.items():
            assert _holes(text) == _holes(english[key]), key


@pytest.mark.parametrize("code", OTHERS)
def test_text_is_in_its_own_script(code: str) -> None:
    english, other = _all_text("en"), _all_text(code)
    same = [k for k, v in other.items() if v == english.get(k)]
    assert len(same) <= SAME_AS_ENGLISH_LIMIT, same
    for key, text in other.items():
        stray = re.sub(f"[{LETTERS[code]}\u0964\u0965]", "", text)
        assert not re.search(r"[\u0900-\u0dff]", stray), key


@pytest.mark.parametrize("code", OTHERS)
def test_the_name_is_written_in_the_language(code: str) -> None:
    text = _all_text(code)
    name = text["screen app.name"]
    assert re.fullmatch(f"[{LETTERS[code]}]+", name)
    assert [k for k, v in text.items() if "Sampati" in v] == []
    named = [k for k, v in _all_text("en").items() if "Sampati" in v]
    assert [k for k in named if name not in text[k]] == []


@pytest.mark.parametrize("code", OTHERS)
def test_alert_text_is_complete_with_the_same_holes(code: str) -> None:
    english, other = _load(messages.LANG_DIR, "en"), _load(messages.LANG_DIR, code)
    assert set(other) == set(english)
    for key, text in other.items():
        if key != "day_time":
            assert _holes(text) == _holes(english[key]), key


@pytest.mark.parametrize("code", LANGUAGES)
def test_every_alert_message_builds(code: str) -> None:
    measures = (
        "camera_health", "vehicles_in_zone", "animals_in_zone", "people_near_vehicle",
        "people_still_in_zone", "people_missing_ppe", "people_in_zone", "other",
    )  # fmt: skip
    built = []
    for measure in measures:
        for compare in ("gt", "gte", "lt", "lte", "eq"):
            facts = messages.Facts(
                "high",
                "Gate rule",
                "Gate",
                measure,
                compare,
                2,
                3,
                AT,
                AT + timedelta(minutes=70),
                found_late=True,
            )
            built.append(messages.opened_text(facts, "Asia/Kolkata", "http://x", code))
            built.append(messages.closed_text(facts, code))
    blocked = messages.Facts("high", "Gate rule", "Gate", "camera_health", "lt", 1, 0, AT, blocked_percent=45)
    assert "45" in messages.meaning(blocked, code)
    built.append(messages.meaning(blocked, code))
    away = messages.Away(AT, AT + timedelta(hours=2), 600, 1)
    built.append(messages.away_text([facts] * 20, away, "Asia/Kolkata", "http://x", code))
    built.append(messages.summary_text([(messages.headline(facts, code), 2)], 90, "http://x", code))
    assert all("{" not in text for text in built)


def test_hindi_alert_is_in_hindi() -> None:
    facts = messages.Facts("high", "Gate rule", "Gate", "people_in_zone", "gt", 0, 1, AT)
    assert "Gate में कोई घुसा" in messages.opened_text(facts, "Asia/Kolkata", "http://x", "hi")


def test_screens_offer_the_same_languages_as_the_settings() -> None:
    source = (ROOT / "frontend" / "src" / "lib" / "i18n.ts").read_text(encoding="utf-8")
    assert tuple(re.findall(r'\{ code: "(\w+)"', source)) == LANGUAGES


def test_server_messages_keep_their_values() -> None:
    known = set(_load_flat_file(SCREEN / "server-hi.json"))
    for code in OTHERS:
        table = _load_flat_file(SCREEN / f"server-{code}.json")
        assert set(table) == known, code
        for english, own in table.items():
            assert _holes(english) == _holes(own), english


def _vision_failures() -> set[str]:
    """What vision stores when a safety kit test or a training check fails; the screens show it."""
    found: set[str] = set()
    for path in [*(ROOT / "vision" / "ppe").glob("*.py"), *(ROOT / "vision" / "training").glob("*.py")]:
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            values: list[ast.expr] = []
            if isinstance(node, ast.Call) and getattr(node.func, "id", "") in ("TrialError", "CheckError"):
                values = node.args
            elif isinstance(node, ast.Assign) and getattr(node.targets[0], "id", "").isupper():
                values = [node.value]
            texts = [v.value for v in values if isinstance(v, ast.Constant) and isinstance(v.value, str)]
            found |= {text for text in texts if text.endswith(".") and " " in text}
    return found


@pytest.mark.parametrize("code", OTHERS)
def test_vision_failures_are_translated(code: str) -> None:
    failures = _vision_failures()
    assert len(failures) >= 10
    assert failures <= set(_load_flat_file(SCREEN / f"server-{code}.json"))


def _load_flat_file(path: Path) -> dict[str, str]:
    data: dict[str, str] = json.loads(path.read_text(encoding="utf-8"))
    return data
