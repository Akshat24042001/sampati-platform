"""dev_env keeps existing values and only adds missing keys."""

from __future__ import annotations

from pathlib import Path

from tools.dev_env import ensure_dev_env


def test_creates_file_with_all_keys(tmp_path: Path) -> None:
    path = tmp_path / "dev.env"
    assert ensure_dev_env(path) is True
    assert "SAMPATI_JWT_SECRET=" in path.read_text(encoding="utf-8")


def test_adds_missing_keys_and_keeps_existing_values(tmp_path: Path) -> None:
    path = tmp_path / "dev.env"
    path.write_text("SAMPATI_OWNER_PASSWORD=keep-me\n", encoding="utf-8")
    assert ensure_dev_env(path) is False
    text = path.read_text(encoding="utf-8")
    assert "SAMPATI_OWNER_PASSWORD=keep-me" in text
    assert text.count("SAMPATI_OWNER_PASSWORD=") == 1
    assert "SAMPATI_JWT_SECRET=" in text
