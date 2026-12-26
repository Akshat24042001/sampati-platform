"""tools/start.py stops early with a plain message when Docker is missing or not running."""

from __future__ import annotations

import os
import shutil
import socket
import subprocess
from typing import Any

import pytest

from tools import start, supervisor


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


def test_a_new_pc_without_the_detector_is_told(monkeypatch: pytest.MonkeyPatch, tmp_path: Any) -> None:
    monkeypatch.setattr(start, "ROOT", tmp_path)
    with pytest.raises(start.StartError, match="people detector is missing"):
        start.check_new_pc(1, True)
    start.check_new_pc(1, False)


def test_changed_screens_are_built_again(monkeypatch: pytest.MonkeyPatch, tmp_path: Any) -> None:
    monkeypatch.setattr(start, "ROOT", tmp_path)
    page, built = tmp_path / "frontend/src/page.tsx", tmp_path / "frontend/out/index.html"
    for file in (page, built):
        file.parent.mkdir(parents=True)
        file.write_text("x")
    os.utime(page, (100, 100))
    os.utime(built, (200, 200))
    assert start.screens_are_current() is True
    os.utime(page, (300, 300))
    assert start.screens_are_current() is False


def test_a_second_start_on_the_same_port_is_told() -> None:
    with socket.socket() as busy:
        busy.bind((start.LOCAL_HOST, 0))
        busy.listen()
        with pytest.raises(start.StartError, match="already answers"):
            start.check_new_pc(busy.getsockname()[1], False)


def test_main_returns_1_without_starting_services(monkeypatch: pytest.MonkeyPatch, tmp_path: Any) -> None:
    monkeypatch.setattr(supervisor, "START_LOCK", tmp_path / "start.lock")
    monkeypatch.setattr(supervisor, "STOP_FILE", tmp_path / "stop")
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
    assert start.has_go2rtc() is False


def test_a_second_start_from_the_same_folder_is_refused(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Any
) -> None:
    monkeypatch.setattr(supervisor, "START_LOCK", tmp_path / "start.lock")
    monkeypatch.setattr(start, "_start", lambda _args: pytest.fail("must not start"))
    lock = supervisor.take_lock(supervisor.START_LOCK)
    assert lock is not None
    with lock:
        assert start.main([]) == 1
