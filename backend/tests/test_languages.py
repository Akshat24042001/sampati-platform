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
# Keys every language must have on screen; other screens fall back to English for now.
EVERYDAY = (
    "app",
    "nav",
    "login",
    "common",
    "errors",
    "alerts",
    "sheet",
    "live",
    "incidents",
    "today",
    "language",
    "aidOnly",
)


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


@pytest.mark.parametrize("code", [c for c in LANGUAGES if c != "en"])
def test_screen_text_covers_the_everyday_screens(code: str) -> None:
    english, other = _load(SCREEN, "en"), _load(SCREEN, code)
    wanted = {k for k in english if k.split(".")[0] in EVERYDAY}
    assert set(other) >= wanted and set(other) <= set(english)
    for key, text in other.items():
        assert _holes(text) == _holes(english[key]), key


@pytest.mark.parametrize("code", [c for c in LANGUAGES if c != "en"])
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


@pytest.mark.parametrize("code", ["hi", "gu"])
def test_hindi_and_gujarati_cover_every_screen_and_setting(code: str) -> None:
    assert set(_load(SCREEN, code)) == set(_load(SCREEN, "en"))
    assert set(labels.load(code)) == set(labels.load())
    assert all(labels.load(code)[key] != text for key, text in labels.load().items())


def test_server_messages_keep_their_values() -> None:
    for code in ("hi", "gu"):
        for english, own in _load_flat_file(SCREEN / f"server-{code}.json").items():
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


@pytest.mark.parametrize("code", ["hi", "gu"])
def test_vision_failures_are_translated(code: str) -> None:
    failures = _vision_failures()
    assert len(failures) >= 10
    assert failures <= set(_load_flat_file(SCREEN / f"server-{code}.json"))


def test_a_language_without_settings_text_reads_in_english() -> None:
    assert labels.load("ta") == labels.load()


def _load_flat_file(path: Path) -> dict[str, str]:
    data: dict[str, str] = json.loads(path.read_text(encoding="utf-8"))
    return data
