"""Keep the parts of Sampati running (R61): restart one that stops, and never leave one behind.

Used by tools/start.py and tools/autostart.py. Windows only.
"""

from __future__ import annotations

import ctypes
import logging
import msvcrt
import subprocess
import time
from collections.abc import Callable, Sequence
from ctypes import wintypes
from pathlib import Path
from typing import IO

logger = logging.getLogger("supervisor")

ROOT = Path(__file__).resolve().parent.parent
LOCAL = ROOT / "local"
STOP_FILE = LOCAL / "stopped-by-user"  # while it exists, nothing starts Sampati by itself
START_LOCK = LOCAL / "start.lock"
FIRST_WAIT_SECONDS = 2.0
LONGEST_WAIT_SECONDS = 60.0
STEADY_SECONDS = 60.0  # a part that ran this long starts again from the first wait
LOOK_SECONDS = 1.0
CHILD_STOP_SECONDS = 10.0

Process = subprocess.Popen[bytes]


class _BasicLimits(ctypes.Structure):
    _fields_ = [
        ("PerProcessUserTimeLimit", ctypes.c_int64),
        ("PerJobUserTimeLimit", ctypes.c_int64),
        ("LimitFlags", wintypes.DWORD),
        ("MinimumWorkingSetSize", ctypes.c_size_t),
        ("MaximumWorkingSetSize", ctypes.c_size_t),
        ("ActiveProcessLimit", wintypes.DWORD),
        ("Affinity", ctypes.c_size_t),
        ("PriorityClass", wintypes.DWORD),
        ("SchedulingClass", wintypes.DWORD),
    ]


class _ExtendedLimits(ctypes.Structure):
    _fields_ = [
        ("BasicLimitInformation", _BasicLimits),
        ("IoInfo", ctypes.c_uint64 * 6),
        ("ProcessMemoryLimit", ctypes.c_size_t),
        ("JobMemoryLimit", ctypes.c_size_t),
        ("PeakProcessMemoryUsed", ctypes.c_size_t),
        ("PeakJobMemoryUsed", ctypes.c_size_t),
    ]


_KILL_ON_JOB_CLOSE = 0x2000
_EXTENDED_LIMIT_INFORMATION = 9


class Tether:
    """Processes tied to this one: Windows ends them when this process ends, even if it is killed.
    Without it a killed start.py leaves the cameras and the web server running with nobody in charge."""

    def __init__(self) -> None:
        self._api = ctypes.WinDLL("kernel32", use_last_error=True)
        self._api.CreateJobObjectW.restype = wintypes.HANDLE
        self._api.SetInformationJobObject.argtypes = [
            wintypes.HANDLE,
            ctypes.c_int,
            ctypes.c_void_p,
            wintypes.DWORD,
        ]
        self._api.AssignProcessToJobObject.argtypes = [wintypes.HANDLE, wintypes.HANDLE]
        limits = _ExtendedLimits()
        limits.BasicLimitInformation.LimitFlags = _KILL_ON_JOB_CLOSE
        self._job = self._api.CreateJobObjectW(None, None)
        done = self._api.SetInformationJobObject(
            self._job, _EXTENDED_LIMIT_INFORMATION, ctypes.byref(limits), ctypes.sizeof(limits)
        )
        if not self._job or not done:
            raise ctypes.WinError(ctypes.get_last_error())

    def tie(self, process: Process) -> None:
        handle = int(process._handle)  # type: ignore[attr-defined]
        if not self._api.AssignProcessToJobObject(self._job, handle) and process.poll() is None:
            logger.warning("Could not tie a part to this window, it may keep running after it closes")


def take_lock(path: Path) -> IO[bytes] | None:
    """The open lock file, or None when another process holds it. Windows frees it if we die."""
    path.parent.mkdir(parents=True, exist_ok=True)
    file = path.open("a+b")
    try:
        file.seek(0)
        msvcrt.locking(file.fileno(), msvcrt.LK_NBLCK, 1)
    except OSError:
        file.close()
        return None
    return file


def is_locked(path: Path) -> bool:
    file = take_lock(path)
    if file is None:
        return True
    file.close()
    return False


def ask_to_stop() -> None:
    STOP_FILE.parent.mkdir(parents=True, exist_ok=True)
    STOP_FILE.write_text("Sampati was stopped on purpose. Start it from the menu.\n", encoding="utf-8")


def allow_start() -> None:
    STOP_FILE.unlink(missing_ok=True)


class Part:
    """One program of Sampati, started again with growing waits whenever it stops."""

    def __init__(self, name: str, spawn: Callable[[], Process]) -> None:
        self.name = name
        self.process: Process | None = None
        self._spawn = spawn
        self._wait = FIRST_WAIT_SECONDS
        self._next_start = 0.0
        self._started = 0.0

    def look(self, now: float) -> None:
        if self.process is not None:
            if self.process.poll() is None:
                if now - self._started >= STEADY_SECONDS:
                    self._wait = FIRST_WAIT_SECONDS
                return
            self.process = None
            self._later(now)
        elif now >= self._next_start:
            self._started = now
            try:
                self.process = self._spawn()
            except Exception:  # whatever went wrong, the other parts must keep running
                logger.exception("%s could not start", self.name)
                self._later(now)

    def _later(self, now: float) -> None:
        logger.error("%s stopped. Starting it again in %.0f s", self.name, self._wait)
        self._next_start = now + self._wait
        self._wait = min(self._wait * 2, LONGEST_WAIT_SECONDS)


def keep_running(parts: Sequence[Part]) -> None:
    """Watch the parts until Ctrl+C or a stop from the menu, then close them all."""
    tether = Tether()
    tied: dict[str, Process] = {}
    try:
        while not STOP_FILE.exists():
            for part in parts:
                part.look(time.monotonic())
                if part.process is not None and tied.get(part.name) is not part.process:
                    tether.tie(part.process)
                    tied[part.name] = part.process
            time.sleep(LOOK_SECONDS)
    except KeyboardInterrupt:
        ask_to_stop()
    finally:
        logger.info("Stopping")
        stop_all([p.process for p in parts if p.process is not None])


def stop_all(processes: Sequence[Process]) -> None:
    for process in processes:
        if process.poll() is None:
            process.terminate()
    for process in processes:
        try:
            process.wait(timeout=CHILD_STOP_SECONDS)
        except subprocess.TimeoutExpired:
            process.kill()
