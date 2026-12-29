"""Shared by all vision tests."""

from __future__ import annotations

from pathlib import Path

import pytest


@pytest.fixture(autouse=True)
def _views_in_a_temporary_folder(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Runners made with the current folder must not leave their learned views in the project."""
    monkeypatch.setattr("vision.camera_runner.VIEWS_DIR", str(tmp_path / "views"))
