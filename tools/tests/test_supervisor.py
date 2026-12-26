"""A part that stops is started again with growing waits, and nothing is left running behind."""

from __future__ import annotations

import subprocess
import sys
import threading
import time
from pathlib import Path

import pytest

from tools import supervisor

SLEEP = [sys.executable, "-c", "import time; time.sleep(60)"]


def _until(done: object, seconds: float = 15.0) -> bool:
    assert callable(done)
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        if done():
            return True
        time.sleep(0.1)
    return False


class FakeProcess:
    def __init__(self) -> None:
        self.code: int | None = None

    def poll(self) -> int | None:
        return self.code


def test_waits_grow_and_reset_after_a_steady_run() -> None:
    made: list[FakeProcess] = []

    def spawn() -> FakeProcess:
        made.append(FakeProcess())
        return made[-1]

    part = supervisor.Part("x", spawn)  # type: ignore[arg-type]
    part.look(0)
    made[-1].code = 1
    part.look(10)  # seen dead, next start at 12
    part.look(11)
    assert len(made) == 1
    part.look(12)
    assert len(made) == 2
    made[-1].code = 1
    part.look(13)  # the second wait is 4 s
    part.look(16)
    assert len(made) == 2
    part.look(17)
    assert len(made) == 3
    part.look(17 + supervisor.STEADY_SECONDS)  # ran long enough: back to the first wait
    made[-1].code = 1
    part.look(100)
    part.look(102)
    assert len(made) == 4


def test_a_part_that_cannot_start_is_tried_again() -> None:
    tries: list[int] = []

    def spawn() -> FakeProcess:
        tries.append(1)
        raise OSError("no")

    part = supervisor.Part("x", spawn)  # type: ignore[arg-type]
    part.look(0)
    part.look(1)
    part.look(2)
    assert len(tries) == 2


def test_one_killed_part_comes_back_and_the_other_is_untouched(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setattr(supervisor, "STOP_FILE", tmp_path / "stop")
    monkeypatch.setattr(supervisor, "FIRST_WAIT_SECONDS", 0.1)
    monkeypatch.setattr(supervisor, "LOOK_SECONDS", 0.05)
    parts = [supervisor.Part(n, lambda: subprocess.Popen(SLEEP)) for n in ("a", "b")]
    watcher = threading.Thread(target=supervisor.keep_running, args=(parts,))
    watcher.start()
    try:
        assert _until(lambda: all(p.process is not None for p in parts))
        first, other = parts[0].process, parts[1].process
        assert first is not None and other is not None
        first.kill()
        assert _until(lambda: parts[0].process not in (None, first))
        assert parts[1].process is other and other.poll() is None
    finally:
        supervisor.ask_to_stop()
        watcher.join(timeout=20)
    assert not watcher.is_alive()
    assert all(p.process is not None and p.process.poll() is not None for p in parts)


def test_a_lock_is_free_again_when_its_owner_is_killed(tmp_path: Path) -> None:
    lock = tmp_path / "x.lock"
    code = (
        "import sys, time; from pathlib import Path; from tools import supervisor;"
        "f = supervisor.take_lock(Path(sys.argv[1])); print('held', flush=True); time.sleep(60)"
    )
    owner = subprocess.Popen(
        [sys.executable, "-c", code, str(lock)], cwd=supervisor.ROOT, stdout=subprocess.PIPE
    )
    assert owner.stdout is not None
    assert owner.stdout.readline().strip() == b"held"
    assert supervisor.is_locked(lock)
    owner.kill()
    owner.wait()
    owner.stdout.close()
    assert _until(lambda: not supervisor.is_locked(lock))


def test_parts_end_when_their_owner_is_killed(tmp_path: Path) -> None:
    beat = tmp_path / "beat"
    child = f"import time, pathlib\nwhile True:\n pathlib.Path({str(beat)!r}).touch(); time.sleep(0.1)"
    code = (
        "import subprocess, sys, time; from tools import supervisor;"
        "t = supervisor.Tether(); p = subprocess.Popen([sys.executable, '-c', sys.argv[1]]);"
        "t.tie(p); print('tied', flush=True); time.sleep(60)"
    )
    owner = subprocess.Popen([sys.executable, "-c", code, child], cwd=supervisor.ROOT, stdout=subprocess.PIPE)
    assert owner.stdout is not None
    assert owner.stdout.readline().strip() == b"tied"
    assert _until(beat.exists)
    owner.kill()
    owner.wait()
    owner.stdout.close()

    def quiet() -> bool:
        before = beat.stat().st_mtime_ns
        time.sleep(1.0)
        return beat.stat().st_mtime_ns == before

    assert _until(quiet)
