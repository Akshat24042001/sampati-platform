"""Start Sampati with nobody at the PC, and keep trying (R61). Run by the tasks in windows_tasks.py.

Waits for Docker, runs tools/start.py without a window and writes its lines to local/logs/sampati.log.
Does nothing when Sampati already runs, or was stopped on purpose since the last sign-in.
Usage: pythonw tools/autostart.py [--signed-in] [--port 8000] [--lan]
"""

from __future__ import annotations

import argparse
import logging
import os
import subprocess
import sys
import time
from logging.handlers import RotatingFileHandler
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from tools import panel, supervisor  # noqa: E402

logger = logging.getLogger("autostart")
AUTOSTART_LOCK = supervisor.LOCAL / "autostart.lock"
LOG_FILE = supervisor.LOCAL / "logs" / "sampati.log"
LOG_BYTES = 5_000_000
LOG_FILES_KEPT = 5
FIRST_WAIT_SECONDS = 10.0
LONGEST_WAIT_SECONDS = 300.0
STEADY_SECONDS = 600.0


def already_running() -> bool:
    if supervisor.is_locked(supervisor.START_LOCK) or supervisor.is_locked(AUTOSTART_LOCK):
        return True
    return any(panel.answers(port) and panel.is_sampati(port) for port in panel.PORTS)


def write_log() -> None:
    LOG_FILE.parent.mkdir(parents=True, exist_ok=True)
    handler = RotatingFileHandler(LOG_FILE, maxBytes=LOG_BYTES, backupCount=LOG_FILES_KEPT, encoding="utf-8")
    handler.setFormatter(logging.Formatter("%(asctime)s %(message)s"))
    logging.basicConfig(level=logging.INFO, handlers=[handler])


def run_once(command: list[str], tether: supervisor.Tether) -> int:
    """Run start.py until it ends, copying its lines to the log."""
    env = {**os.environ, "PYTHONUNBUFFERED": "1", "PYTHONIOENCODING": "utf-8"}
    # stdin is an empty pipe, so a step that would ask for a login skips it instead of waiting.
    child = subprocess.Popen(
        command,
        cwd=ROOT,
        env=env,
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
    )
    tether.tie(child)
    assert child.stdin is not None and child.stdout is not None
    child.stdin.close()
    for line in child.stdout:
        logger.info("%s", line.decode("utf-8", errors="replace").rstrip())
    return child.wait()


def pick_port(wanted: int) -> int:
    return panel.choose_port()[0] if panel.answers(wanted) else wanted


def keep_trying(port: int, lan: bool) -> None:
    tether = supervisor.Tether()
    wait = FIRST_WAIT_SECONDS
    while not supervisor.STOP_FILE.exists():
        began = time.monotonic()
        try:
            if panel.ensure_docker():
                command = [sys.executable, "tools/start.py", "--port", str(pick_port(port))]
                command += ["--no-demo", "--unattended", *(["--lan"] if lan else [])]
                logger.info("Sampati ended with code %d", run_once(command, tether))
        except Exception:  # nobody is there to start it again
            logger.exception("Could not start Sampati")
        if time.monotonic() - began >= STEADY_SECONDS:
            wait = FIRST_WAIT_SECONDS
        _rest(wait)
        wait = min(wait * 2, LONGEST_WAIT_SECONDS)
    logger.info("Stopped on purpose")


def _rest(seconds: float) -> None:
    until = time.monotonic() + seconds
    while time.monotonic() < until and not supervisor.STOP_FILE.exists():
        time.sleep(1.0)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Start Sampati without anyone at the PC.")
    parser.add_argument("--port", type=int, default=8000)
    parser.add_argument("--lan", action="store_true")
    parser.add_argument("--signed-in", action="store_true", help="forget an earlier stop from the menu")
    parser.add_argument("--keep", action="store_true", help=argparse.SUPPRESS)
    args = parser.parse_args(argv)
    if args.signed_in:
        supervisor.allow_start()
    if supervisor.STOP_FILE.exists():
        return 0
    if not args.keep:
        if not already_running():
            # A console nobody sees: the programs started from it do not open windows of their own.
            again = [str(Path(sys.executable).with_name("python.exe")), __file__, "--keep"]
            again += ["--port", str(args.port), *(["--lan"] if args.lan else [])]
            subprocess.Popen(again, cwd=ROOT, creationflags=subprocess.CREATE_NO_WINDOW)
        return 0
    lock = supervisor.take_lock(AUTOSTART_LOCK)
    if lock is None:
        return 0
    with lock:
        write_log()
        keep_trying(args.port, args.lan)
    return 0


if __name__ == "__main__":
    sys.exit(main())
