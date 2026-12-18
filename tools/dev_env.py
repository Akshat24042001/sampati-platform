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
        "SAMPATI_VISION_USER=sampati_vision",
        f"SAMPATI_VISION_PASSWORD={secrets.token_urlsafe(PASSWORD_BYTES)}",
        f"SAMPATI_JWT_SECRET={secrets.token_urlsafe(PASSWORD_BYTES * 2)}",
    ]
    return "\n".join(lines) + "\n"


def ensure_dev_env(path: Path = DEV_ENV) -> bool:
    """Write the file if missing, else add only keys it lacks (existing values are kept).

    Returns True when the file was created.
    """
    if not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(build_env_text(), encoding="utf-8")
        return True
    text = path.read_text(encoding="utf-8")
    have = {line.split("=", 1)[0] for line in text.splitlines() if "=" in line}
    missing = [line for line in build_env_text().splitlines() if line.split("=", 1)[0] not in have]
    if missing:
        sep = "" if text.endswith("\n") or not text else "\n"
        path.write_text(text + sep + "\n".join(missing) + "\n", encoding="utf-8")
        logger.info("added %d missing keys", len(missing))
    return False


def main() -> int:
    logging.basicConfig(level=logging.INFO, format="%(message)s", stream=sys.stdout)
    created = ensure_dev_env()
    logger.info("created %s" if created else "kept existing %s", DEV_ENV)
    return 0


if __name__ == "__main__":
    sys.exit(main())
