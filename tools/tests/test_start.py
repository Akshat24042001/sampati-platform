"""tools/start.py stops early with a plain message when Docker is missing or not running."""

from __future__ import annotations

import shutil
import subprocess
from typing import Any

import pytest

from tools import start


def test_no_docker_gives_a_plain_message(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(shutil, "which", lambda _name: None)
    with pytest.raises(start.StartError, match="Docker is not installed"):
        start.start_database()


def test_docker_not_running_gives_a_plain_message(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(shutil, "which", lambda _name: "docker")

    def failed(*_args: Any, **_kwargs: Any) -> subprocess.CompletedProcess[bytes]:
        return subprocess.CompletedProcess(args=[], returncode=1)

    monkeypatch.setattr(subprocess, "run", failed)
    with pytest.raises(start.StartError, match="Docker is not running"):
        start.start_database()


def test_main_returns_1_without_starting_services(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(start, "ensure_dev_env", lambda: False)
    monkeypatch.setattr(shutil, "which", lambda _name: None)
    started: list[bool] = []

    def run_services(*_args: Any) -> int:
        started.append(True)
        return 0

    monkeypatch.setattr(start, "run_services", run_services)
    assert start.main([]) == 1
    assert not started


def test_missing_go2rtc_is_skipped_with_a_line(monkeypatch: pytest.MonkeyPatch, tmp_path: Any) -> None:
    monkeypatch.setattr(start, "GO2RTC_EXE", tmp_path / "none.exe")
    assert start.start_go2rtc() is None
