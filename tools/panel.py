"""The start menu behind "Start Sampati.bat", so no command has to be remembered.

Starts Docker Desktop if needed, picks a free web port, runs tools/start.py and opens the browser.
"""

from __future__ import annotations

import logging
import os
import shutil
import socket
import subprocess
import sys
import threading
import time
import webbrowser
from pathlib import Path
from urllib.error import URLError
from urllib.request import urlopen

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from tools import supervisor, windows_tasks  # noqa: E402
from tools.start import COMPOSE, LOCAL_HOST, docker_ready  # noqa: E402

logger = logging.getLogger("panel")
PORTS = tuple(range(8000, 8010))
DOCKER_EXE = Path(os.environ.get("PROGRAMFILES", r"C:\Program Files")) / "Docker/Docker/Docker Desktop.exe"
DOCKER_WAIT_SECONDS = 240.0
OPEN_WAIT_SECONDS = 600.0
POLL_SECONDS = 3.0
STOP_WAIT_SECONDS = 60.0
MENU = """
  SAMPATI

  1. Start Sampati
  2. Start Sampati, and let phones on the same Wi-Fi open it
  3. Make a new Owner login (if you forgot yours)
  4. Stop the database (frees memory, use after closing Sampati)
  5. Start Sampati by itself with Windows: turn on or off
  6. Stop Sampati
  7. Exit
"""


def answers(port: int) -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as probe:
        probe.settimeout(1.0)
        return probe.connect_ex((LOCAL_HOST, port)) == 0


def is_sampati(port: int) -> bool:
    try:
        with urlopen(f"http://{LOCAL_HOST}:{port}/", timeout=3) as reply:
            return b"<title>Sampati" in reply.read(20_000)
    except (URLError, OSError):
        return False


def choose_port() -> tuple[int, bool]:
    """(port, already running). A port where Sampati answers wins over a free one."""
    busy = [port for port in PORTS if answers(port)]
    for port in busy:
        if is_sampati(port):
            return port, True
    for port in PORTS:
        if port not in busy:
            return port, False
    raise RuntimeError(f"Ports {PORTS[0]} to {PORTS[-1]} are all in use. Restart the PC and try again.")


def ensure_docker() -> bool:
    logger.info("Checking Docker...")
    if shutil.which("docker") is None:
        logger.error("Docker Desktop is not installed. Install it, then try again.")
        return False
    if docker_ready():
        return True
    if not DOCKER_EXE.exists():
        logger.error("Docker Desktop is not installed. Install it, then try again.")
        return False
    logger.info("Starting Docker Desktop. This can take a few minutes.")
    subprocess.Popen([str(DOCKER_EXE)])
    deadline = time.monotonic() + DOCKER_WAIT_SECONDS
    while time.monotonic() < deadline:
        time.sleep(POLL_SECONDS)
        if docker_ready():
            return True
    logger.error("Docker did not get ready. Open Docker Desktop, check for a message, then try again.")
    return False


def open_when_ready(port: int, stop: threading.Event) -> None:
    deadline = time.monotonic() + OPEN_WAIT_SECONDS
    while not stop.wait(POLL_SECONDS) and time.monotonic() < deadline:
        if is_sampati(port):
            webbrowser.open(f"http://{LOCAL_HOST}:{port}")
            logger.info("Opened http://%s:%d in your browser.", LOCAL_HOST, port)
            logger.info("Keep this window open. To stop Sampati press Ctrl+C here.")
            return


def start(lan: bool) -> None:
    logger.info("Starting. Please wait, lines will appear here.")
    supervisor.allow_start()
    port, running = choose_port()
    if running:
        logger.info("Sampati is already running. Opening it.")
        webbrowser.open(f"http://{LOCAL_HOST}:{port}")
        return
    if not ensure_docker():
        return
    stop = threading.Event()
    threading.Thread(target=open_when_ready, args=(port, stop), daemon=True).start()
    # --no-demo: the real site must not get the demo camera back.
    command = [sys.executable, "tools/start.py", "--port", str(port), "--no-demo"]
    child = subprocess.Popen([*command, "--lan"] if lan else command, cwd=ROOT)
    try:
        child.wait()
    except KeyboardInterrupt:
        child.wait()  # Ctrl+C reaches start.py too; let it close everything first
    finally:
        stop.set()


def new_owner() -> None:
    if not ensure_docker():
        return
    subprocess.run([*COMPOSE, "up", "-d"], cwd=ROOT, check=False)
    name = input("New username: ").strip()
    if name:
        module = "backend.app.modules.access.cli"
        subprocess.run(
            [sys.executable, "-m", module, "create-owner", "--username", name], cwd=ROOT, check=False
        )


def stop_database() -> None:
    if not docker_ready():
        logger.info("Docker is not running, so the database is already stopped.")
        return
    if choose_port()[1]:
        logger.info("Sampati is still running. Stop it first (type 6).")
        return
    subprocess.run([*COMPOSE, "stop"], cwd=ROOT, check=False)


def stop_sampati() -> None:
    supervisor.ask_to_stop()
    logger.info("Stopping. It stays stopped until you start it here or sign in to Windows again.")
    deadline = time.monotonic() + STOP_WAIT_SECONDS
    while supervisor.is_locked(supervisor.START_LOCK) and time.monotonic() < deadline:
        time.sleep(1.0)
    if choose_port()[1]:
        logger.info("Sampati still answers. If its window is open, press Ctrl+C there.")
    else:
        logger.info("Sampati is stopped.")


def switch_autostart() -> None:
    if windows_tasks.is_on():
        off = windows_tasks.turn_off()
        logger.info("Starting with Windows is now off." if off else "Windows refused. Nothing changed.")
        return
    phones = input("Let phones on the same Wi-Fi open it too? (y/n): ").strip().lower() == "y"
    arguments = f"--port {choose_port()[0]}" + (" --lan" if phones else "")
    if not windows_tasks.turn_on(ROOT / "tools" / "autostart.py", arguments):
        logger.error("Windows refused to add the start tasks. Nothing changed.")
        return
    logger.info("On. Sampati starts when someone signs in to Windows, without a window.")
    logger.info("Windows also looks every 5 minutes and starts it again if it stopped.")
    logger.info("Its lines go to local\\logs\\sampati.log. To stop it, type 6 here.")


def main() -> int:
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    actions = {
        "1": lambda: start(lan=False),
        "2": lambda: start(lan=True),
        "3": new_owner,
        "4": stop_database,
        "5": switch_autostart,
        "6": stop_sampati,
    }
    while True:
        logger.info(MENU)
        try:
            choice = input("Type a number and press Enter: ").strip()
            if choice == "7":
                return 0
            if choice in actions:
                actions[choice]()
        except (KeyboardInterrupt, EOFError):
            return 0
        except RuntimeError as exc:
            logger.error("%s", exc)


if __name__ == "__main__":
    sys.exit(main())
