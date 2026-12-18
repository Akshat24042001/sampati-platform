"""The declaration list: unique keys, defaults inside limits, every key has a label and help text."""

from __future__ import annotations

import dataclasses

import pytest

from backend.app.core import registry
from backend.app.core.registry import RegistryError, check_defs, check_value
from backend.app.core.registry_defs import SETTING_DEFS
from backend.app.modules.settings import labels

PHASE_KEYS = {
    "camera.checks_per_second", "camera.detection_stream", "detect.model", "detect.min_confidence",
    "track.keep_lost_seconds", "zone.min_people", "count.smoothing_seconds", "health.no_frame_seconds",
    "access.lockout_attempts", "access.lockout_minutes", "access.refresh_days", "access.token_minutes",
}  # fmt: skip


def test_registry_loads_and_has_the_phase_keys() -> None:
    assert set(registry.REGISTRY) >= PHASE_KEYS
    assert len(registry.REGISTRY) == len(SETTING_DEFS)


def test_duplicate_key_is_refused() -> None:
    with pytest.raises(RegistryError, match="declared twice"):
        check_defs((SETTING_DEFS[0], SETTING_DEFS[0]))


def test_default_outside_limits_is_refused() -> None:
    bad = dataclasses.replace(registry.REGISTRY["camera.checks_per_second"], default=99.0)
    with pytest.raises(RegistryError, match=r"camera\.checks_per_second"):
        check_defs((bad,))


def test_every_key_has_label_and_help() -> None:
    text = labels.load()
    assert set(text) == set(registry.REGISTRY), "lang file and registry must list the same keys"
    for key, entry in text.items():
        assert entry.get("label", "").strip(), key
        assert entry.get("help", "").strip(), key
        assert "\u2014" not in entry["label"] + entry["help"], f"em dash in {key}"


@pytest.mark.parametrize(
    ("key", "value"),
    [
        ("camera.checks_per_second", 0.1),
        ("camera.checks_per_second", 11),
        ("camera.checks_per_second", "fast"),
        ("camera.checks_per_second", True),
        ("health.dark_level", 1.5),
        ("detect.model", "huge"),
        ("camera.enabled", "yes"),
    ],
)
def test_bad_values_are_refused(key: str, value: object) -> None:
    with pytest.raises(ValueError, match=r"\w"):
        check_value(registry.REGISTRY[key], value)


def test_good_values_come_back_in_stored_type() -> None:
    assert check_value(registry.REGISTRY["camera.checks_per_second"], 5) == 5.0
    assert isinstance(check_value(registry.REGISTRY["camera.checks_per_second"], 5), float)
    assert check_value(registry.REGISTRY["detect.model"], "small") == "small"
