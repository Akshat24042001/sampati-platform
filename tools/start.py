"""Start the whole platform on this PC with one command. Never prints passwords.

Steps: check what a new PC may lack, make local/dev.env if missing, start the database (Docker), run
migrations, add the demo data, build the screens if they changed, ask for the first login, then run the
API (serving the screens), go2rtc, the vision service and the local buffer together. A part that stops is
started again by itself. Ctrl+C stops all.
Usage: .venv/Scripts/python tools/start.py [--port 8000] [--build] [--no-demo] [--no-vision]
       [--lan] [--unattended]
"""

from __future__ import annotations

import argparse
import logging
import os
import shutil
import socket
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from tools import supervisor  # noqa: E402
from tools.dev_env import DEV_ENV, ensure_dev_env  # noqa: E402
from tools.go2rtc_config import CONFIG_PATH  # noqa: E402

logger = logging.getLogger("start")
PY = sys.executable
COMPOSE = ["docker", "compose", "-f", "infra/compose.dev.yml", "--env-file", str(DEV_ENV)]
DB_WAIT_SECONDS = 60.0
DOCKER_CHECK_SECONDS = 30.0
DB_RETRY_SECONDS = 2.0
DEFAULT_PORT = 8000
LOCAL_HOST = "127.0.0.1"
GO2RTC_EXE = ROOT / "local" / "bin" / "go2rtc.exe"


class StartError(Exception):
    """A step failed; the message says what to do."""


def _run(args: list[str], what: str) -> None:
    logger.info("%s", what)
    if subprocess.run(args, cwd=ROOT, check=False).returncode != 0:
        raise StartError(f"{what} failed. See the lines above.")


def docker_ready() -> bool:
    """True when the Docker engine answers. `docker version`, not `docker info`: info also loads
    every Docker add-on, and one of them can hang for many minutes."""
    try:
        done = subprocess.run(
            ["docker", "version", "--format", "{{.Server.Version}}"],
            cwd=ROOT,
            capture_output=True,
            check=False,
            timeout=DOCKER_CHECK_SECONDS,
        )
    except subprocess.TimeoutExpired:
        return False
    return done.returncode == 0


def start_database() -> None:
    if shutil.which("docker") is None:
        raise StartError("Docker is not installed. Install Docker Desktop, start it, then run this again.")
    if not docker_ready():
        raise StartError(
            "Docker is not running. Start Docker Desktop, wait until it says running, then run this again."
        )
    _run([*COMPOSE, "up", "-d"], "Starting the database")


def migrate() -> None:
    """Run migrations, retrying while the database is still starting."""
    deadline = time.monotonic() + DB_WAIT_SECONDS
    args = [PY, "-m", "alembic", "-c", "backend/alembic.ini", "upgrade", "head"]
    logger.info("Updating the database tables")
    while True:
        done = subprocess.run(args, cwd=ROOT, capture_output=True, text=True, check=False)
        if done.returncode == 0:
            return
        if time.monotonic() > deadline:
            sys.stderr.write(done.stderr[-2000:])
            raise StartError(
                "The database did not answer in time. Check Docker Desktop, then run this again."
            )
        time.sleep(DB_RETRY_SECONDS)


def check_new_pc(port: int, with_vision: bool) -> None:
    """Things a new PC often lacks, said plainly before anything starts."""
    if with_vision and not any((ROOT / "models").glob("*.onnx")):
        raise StartError(
            "The people detector is missing. Copy the models folder from a PC where Sampati works "
            "(it is not in git), or see README, Re-exporting the detection model."
        )
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as probe:
        if probe.connect_ex((LOCAL_HOST, port)) == 0:
            raise StartError(
                f"Something already answers at http://{LOCAL_HOST}:{port}. Sampati may be running in "
                "another window. Close it first, or use --port with another number."
            )


def screens_are_current() -> bool:
    """False when never built, or when a screen file changed after the last build."""
    built = ROOT / "frontend" / "out" / "index.html"
    if not built.exists():
        return False
    since = built.stat().st_mtime
    return all(f.stat().st_mtime <= since for f in (ROOT / "frontend" / "src").rglob("*") if f.is_file())


def build_screens(force: bool) -> None:
    if not force and screens_are_current():
        return
    pnpm = shutil.which("pnpm")
    if pnpm is None:
        raise StartError(
            "pnpm is not installed, so the screens cannot be built. See README, Frontend dev start."
        )
    _run([pnpm, "-C", "frontend", "install", "--frozen-lockfile"], "Installing screen packages")
    _run([pnpm, "-C", "frontend", "build"], "Building the screens")


def has_go2rtc() -> bool:
    if not GO2RTC_EXE.exists():
        logger.info(
            "go2rtc is not installed (local/bin/go2rtc.exe), so CAMERAS WILL NOT BE WATCHED. "
            "Copy that file from a PC where Sampati works, or see README, Live video."
        )
        return False
    return True


def start_go2rtc() -> subprocess.Popen[bytes]:
    """Write the go2rtc config and start go2rtc. Its output is dropped: it could hold camera addresses."""
    _run([PY, "-m", "tools.go2rtc_config"], "Writing the go2rtc config")
    return subprocess.Popen(
        [str(GO2RTC_EXE), "-config", str(CONFIG_PATH)],
        cwd=ROOT,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )


# Only with --lan, for phones on the same office network. Never forward this port on the router.
LAN_HOST = "0.0.0.0"


def lan_address() -> str | None:
    """This PC's address on the local network (the one used to reach other machines), or None."""
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as probe:
        try:
            probe.connect(("192.0.2.1", 9))  # documentation address: no packet is sent for UDP connect
            return str(probe.getsockname()[0])
        except OSError:
            return None


def run_services(port: int, with_vision: bool, lan: bool = False) -> int:
    env = {**os.environ, "SAMPATI_SERVE_UI": "1"}
    address = lan_address() if lan else None
    # Links in Telegram messages use the port chosen here, and this PC's network address with --lan.
    # An address set by hand in local/dev.env stays.
    if address or "SAMPATI_PUBLIC_URL=" not in DEV_ENV.read_text(encoding="utf-8"):
        env.setdefault("SAMPATI_PUBLIC_URL", f"http://{address or LOCAL_HOST}:{port}")
    api = [
        PY,
        "-m",
        "uvicorn",
        "backend.app.main:app",
        "--host",
        LAN_HOST if lan else LOCAL_HOST,
        "--port",
        str(port),
        "--no-access-log",
    ]

    def part(name: str, command: list[str]) -> supervisor.Part:
        return supervisor.Part(name, lambda: subprocess.Popen(command, cwd=ROOT, env=env))

    parts = [part("The web server", api)]
    if has_go2rtc():
        parts.append(supervisor.Part("Camera video (go2rtc)", start_go2rtc))
    if with_vision:
        parts.append(part("The camera watcher", [PY, "-m", "vision.service"]))
    parts.append(part("The local recorder", [PY, "-m", "buffer.service"]))
    logger.info("Sampati is starting at http://127.0.0.1:%d  (Ctrl+C stops it)", port)
    address = lan_address() if lan else None
    if address:
        logger.info("Phones on the same network: http://%s:%d  (Windows may ask to allow it)", address, port)
    supervisor.keep_running(parts)
    return 0


def main(argv: list[str] | None = None) -> int:
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    parser = argparse.ArgumentParser(description="Start the whole Sampati platform on this PC.")
    parser.add_argument("--port", type=int, default=DEFAULT_PORT, help="web address port (default 8000)")
    parser.add_argument("--build", action="store_true", help="rebuild the screens even if they exist")
    parser.add_argument("--no-demo", action="store_true", help="do not add the demo camera, zone and rule")
    parser.add_argument("--no-vision", action="store_true", help="start the screens and API only")
    parser.add_argument("--lan", action="store_true", help="also answer devices on the office network")
    parser.add_argument("--unattended", action="store_true", help="started by Windows, nobody is watching")
    args = parser.parse_args(argv)
    lock = supervisor.take_lock(supervisor.START_LOCK)  # held until this program ends
    if lock is None:
        logger.error("Sampati is already running from this folder. Stop it first.")
        return 1
    if not args.unattended:
        supervisor.allow_start()
    with lock:
        return _start(args)


def _start(args: argparse.Namespace) -> int:
    try:
        if ensure_dev_env():
            logger.info("Wrote missing values to local/dev.env (random passwords, never shown)")
        check_new_pc(args.port, not args.no_vision)
        start_database()
        migrate()
        if args.no_demo:
            _run([PY, "tools/seed_demo.py", "--site-only"], "Checking the site")
        else:
            _run([PY, "tools/seed_demo.py"], "Adding the demo data (safe to repeat)")
        build_screens(args.build)
        _run([PY, "-m", "backend.app.modules.access.cli", "first-owner"], "Checking the logins")
    except StartError as exc:
        logger.error("%s", exc)
        return 1
    return run_services(args.port, not args.no_vision, lan=args.lan)


if __name__ == "__main__":
    sys.exit(main())
