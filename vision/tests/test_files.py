"""Replacing a file the API is reading: retried, then dropped quietly (Windows WinError 5)."""

from __future__ import annotations

import logging
import os
from datetime import UTC, datetime
from pathlib import Path

import numpy as np
import pytest

from vision import files
from vision.debug_frame import DetectionWriter


def _locked_for(monkeypatch: pytest.MonkeyPatch, failures: int) -> list[int]:
    calls = [0]
    real = os.replace

    def fake(src: Path, dst: Path) -> None:
        calls[0] += 1
        if calls[0] <= failures:
            raise PermissionError(13, "Access is denied")
        real(src, dst)

    monkeypatch.setattr("vision.files.os.replace", fake)
    return calls


def test_a_short_lock_is_retried(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    calls = _locked_for(monkeypatch, 2)
    temp, target = tmp_path / "a.tmp", tmp_path / "a.jpg"
    temp.write_bytes(b"new")
    assert files.replace_retrying(temp, target, wait=0)
    assert target.read_bytes() == b"new" and calls[0] == 3


def test_a_long_lock_drops_the_new_file(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    _locked_for(monkeypatch, 99)
    temp, target = tmp_path / "a.tmp", tmp_path / "a.jpg"
    temp.write_bytes(b"new")
    target.write_bytes(b"old")
    assert not files.replace_retrying(temp, target, wait=0)
    assert target.read_bytes() == b"old" and not temp.exists()


def test_writer_warns_once_a_minute(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    _locked_for(monkeypatch, 10_000)
    writer = DetectionWriter(tmp_path / "c.jpg", "Gate", 70, 320)
    image = np.zeros((40, 80, 3), dtype=np.uint8)
    with caplog.at_level(logging.DEBUG, logger="vision.debug_frame"):
        for _ in range(3):
            writer.write(image, [], [], [], datetime(2026, 12, 22, tzinfo=UTC))
    warnings = [r for r in caplog.records if r.levelno == logging.WARNING]
    assert len(warnings) == 1
    assert not any(r.levelno >= logging.ERROR for r in caplog.records)
