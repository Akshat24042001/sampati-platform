"""Create local/dev.env with random dev database passwords if it is missing.

Never prints passwords. Never touches the project .env file.
"""

from __future__ import annotations

import logging
import secrets
import sys
from pathlib import Path

logger = logging.getLogger("dev_env")

ROOT = Path(__file__).resolve().parent.parent
DEV_ENV = ROOT / "local" / "dev.env"
PASSWORD_BYTES = 24


def build_env_text() -> str:
    lines = [
        "SAMPATI_DB_HOST=127.0.0.1",
        "SAMPATI_DB_PORT=5433",
        "SAMPATI_DB_NAME=sampati",
        "SAMPATI_OWNER_USER=sampati_owner",
        f"SAMPATI_OWNER_PASSWORD={secrets.token_urlsafe(PASSWORD_BYTES)}",
        "SAMPATI_APP_USER=sampati_app",
        f"SAMPATI_APP_PASSWORD={secrets.token_urlsafe(PASSWORD_BYTES)}",
    ]
    return "\n".join(lines) + "\n"


def ensure_dev_env(path: Path = DEV_ENV) -> bool:
    """Write the file if missing. Returns True when it was created."""
    if path.exists():
        return False
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(build_env_text(), encoding="utf-8")
    return True


def main() -> int:
    logging.basicConfig(level=logging.INFO, format="%(message)s", stream=sys.stdout)
    created = ensure_dev_env()
    logger.info("created %s" if created else "kept existing %s", DEV_ENV)
    return 0


if __name__ == "__main__":
    sys.exit(main())
