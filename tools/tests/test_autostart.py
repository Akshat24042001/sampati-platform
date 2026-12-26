"""Starting with Windows: when it starts, when it leaves things alone, and that it keeps trying."""

from __future__ import annotations

import logging
import subprocess
import sys
from pathlib import Path
from typing import Any
from xml.etree import ElementTree

import pytest

from tools import autostart, panel, supervisor, windows_tasks


@pytest.fixture(autouse=True)
def _own_folder(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setattr(supervisor, "STOP_FILE", tmp_path / "stop")
    monkeypatch.setattr(supervisor, "START_LOCK", tmp_path / "start.lock")
    monkeypatch.setattr(autostart, "AUTOSTART_LOCK", tmp_path / "auto.lock")
    monkeypatch.setattr(panel, "answers", lambda _port: False)


@pytest.fixture
def spawned(monkeypatch: pytest.MonkeyPatch) -> list[list[str]]:
    calls: list[list[str]] = []
    monkeypatch.setattr(subprocess, "Popen", lambda args, **_kw: calls.append(args))
    return calls


def test_starts_when_nothing_runs(spawned: list[list[str]]) -> None:
    autostart.main(["--port", "8002", "--lan"])
    assert spawned[0][-4:] == ["--keep", "--port", "8002", "--lan"]


def test_leaves_a_running_sampati_alone(spawned: list[list[str]]) -> None:
    lock = supervisor.take_lock(supervisor.START_LOCK)
    assert lock is not None
    with lock:
        autostart.main([])
    assert not spawned


def test_a_stop_on_purpose_lasts_until_the_next_sign_in(spawned: list[list[str]]) -> None:
    supervisor.ask_to_stop()
    autostart.main([])
    assert not spawned
    autostart.main(["--signed-in"])
    assert len(spawned) == 1


def test_keeps_trying_when_docker_is_late(monkeypatch: pytest.MonkeyPatch) -> None:
    ready = iter([False, False, True])
    waits: list[float] = []
    runs: list[list[str]] = []

    def run_once(command: list[str], _tether: Any) -> int:
        runs.append(command)
        supervisor.ask_to_stop()
        return 0

    monkeypatch.setattr(panel, "ensure_docker", lambda: next(ready))
    monkeypatch.setattr(autostart, "run_once", run_once)
    monkeypatch.setattr(autostart, "_rest", waits.append)
    autostart.keep_trying(8000, lan=False)
    assert waits[:2] == [10.0, 20.0]
    assert len(runs) == 1 and "--unattended" in runs[0]


def test_lines_are_logged_and_input_is_not_a_terminal(caplog: pytest.LogCaptureFixture) -> None:
    code = "import sys; print('asks', sys.stdin.isatty()); sys.exit(3)"
    with caplog.at_level(logging.INFO):
        assert autostart.run_once([sys.executable, "-c", code], supervisor.Tether()) == 3
    assert "asks False" in caplog.text


def test_the_task_has_no_time_limit_and_runs_on_battery() -> None:
    xml = windows_tasks.task_xml("<X>{user}</X>", Path(r"C:\a & b\tools\autostart.py"), "--port 8000")
    text = {
        e.tag.split("}")[1]: e.text for e in ElementTree.fromstring(xml.split("\n", 1)[1]).iter() if e.text
    }
    assert text["ExecutionTimeLimit"] == "PT0S"
    assert text["DisallowStartIfOnBatteries"] == "false"
    assert text["Priority"] == "5"
    assert text["Arguments"] == '"C:\\a & b\\tools\\autostart.py" --port 8000'
    assert text["WorkingDirectory"] == "C:\\a & b"
