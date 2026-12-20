"""Buffer settings from environment variables, with `local/dev.env` as a fallback. `.env` is never read.

Uses the vision database role: it can read cameras (not their passwords) and settings.
"""

from __future__ import annotations

import os
from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path

from sqlalchemy.engine import URL

ROOT_DIR = Path(__file__).resolve().parent.parent
DEV_ENV_FILE = ROOT_DIR / "local" / "dev.env"
PREFIX = "SAMPATI_"
DEFAULT_DIR = "local/buffer"


@dataclass(frozen=True)
class ServiceConfig:
    db_host: str = "127.0.0.1"
    db_port: int = 5433
    db_name: str = "sampati"
    db_user: str = "sampati_vision"
    db_password: str = field(default="", repr=False)
    go2rtc_host: str = "127.0.0.1"
    go2rtc_rtsp_port: int = 8554
    root: Path = ROOT_DIR / DEFAULT_DIR
    poll_seconds: float = 30.0

    def database_url(self) -> URL:
        return URL.create(
            "postgresql+asyncpg",
            username=self.db_user,
            password=self.db_password,
            host=self.db_host,
            port=self.db_port,
            database=self.db_name,
        )

    def stream_url(self, camera_id: str) -> str:
        return f"rtsp://{self.go2rtc_host}:{self.go2rtc_rtsp_port}/{camera_id}"


def _read_env_file(path: Path) -> dict[str, str]:
    if not path.is_file():
        return {}
    values: dict[str, str] = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        text = line.strip()
        if text and not text.startswith("#") and "=" in text:
            key, _, value = text.partition("=")
            values[key.strip()] = value.strip().strip("'\"")
    return values


def load_config(environ: Mapping[str, str] | None = None, env_file: Path | None = None) -> ServiceConfig:
    merged = {**_read_env_file(env_file or DEV_ENV_FILE), **(os.environ if environ is None else environ)}

    def get(name: str, default: str) -> str:
        return merged.get(PREFIX + name, default)

    root = Path(get("BUFFER_DIR", DEFAULT_DIR))
    return ServiceConfig(
        db_host=get("DB_HOST", "127.0.0.1"),
        db_port=int(get("DB_PORT", "5433")),
        db_name=get("DB_NAME", "sampati"),
        db_user=get("VISION_USER", "sampati_vision"),
        db_password=get("VISION_PASSWORD", ""),
        go2rtc_host=get("VISION_GO2RTC_HOST", "127.0.0.1"),
        go2rtc_rtsp_port=int(get("VISION_GO2RTC_RTSP_PORT", "8554")),
        root=root if root.is_absolute() else ROOT_DIR / root,
    )
