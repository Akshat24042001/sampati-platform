"""Import cameras from cam-era's data (names, addresses, logins only) into Sampati's own stores.

Writes local/cameras.json (no secrets) and secrets/cameras.enc (AES-GCM). Logs names and counts.
"""

from __future__ import annotations

import json
import logging
import sqlite3
import sys
from pathlib import Path
from typing import Any

from contracts.secret_store import write_secrets
from tools.camera_store import CAMERAS_ENC, CAMERAS_JSON
from tools.dpapi import unprotect

logger = logging.getLogger("import_cameras")

CAMERA_DB = Path(r"D:\Development\cam-era\data_v2\aivaura.db")
SECRETS_DIR = CAMERA_DB.parent / "secrets"
_COLUMNS = "id, name, host, port, brand, main_path, sub_path, username"


def _decode_password(blob: bytes) -> str:
    return unprotect(blob).decode("utf-8")


def import_cameras(db: Path, secrets_dir: Path, out_json: Path, out_enc: Path) -> list[str]:
    conn = sqlite3.connect(f"file:{db.as_posix()}?mode=ro", uri=True)
    try:
        rows = conn.execute(f"SELECT {_COLUMNS} FROM cameras ORDER BY id").fetchall()
    finally:
        conn.close()
    public: list[dict[str, Any]] = []
    logins: dict[str, dict[str, str]] = {}
    for cam_id, name, host, port, brand, main_path, sub_path, username in rows:
        blob_file = secrets_dir / f"camera_{cam_id}.bin"
        if not blob_file.exists():
            logger.warning("no stored login for %s, skipped", name)
            continue
        try:
            password = _decode_password(blob_file.read_bytes())
        except OSError:
            logger.warning("cannot decrypt login for %s, skipped", name)
            continue
        public.append(
            {
                "id": str(cam_id),
                "name": name,
                "host": host,
                "port": port,
                "brand": brand,
                "main_path": main_path,
                "sub_path": sub_path,
            }
        )
        logins[str(cam_id)] = {"username": username, "password": password}
    out_json.parent.mkdir(parents=True, exist_ok=True)
    out_json.write_text(json.dumps(public, indent=2), encoding="utf-8")
    write_secrets(out_enc, logins)
    return [str(p["name"]) for p in public]


def main() -> int:
    logging.basicConfig(level=logging.INFO, format="%(message)s", stream=sys.stdout)
    names = import_cameras(CAMERA_DB, SECRETS_DIR, CAMERAS_JSON, CAMERAS_ENC)
    logger.info("imported %d cameras: %s", len(names), ", ".join(names))
    return 0 if names else 1


if __name__ == "__main__":
    sys.exit(main())
