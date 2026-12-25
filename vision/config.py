"""Vision settings from environment variables, with `local/dev.env` as a fallback for development.

Only the vision database role is used here. It can read the setup and write the event tables
(D26). `.env` is never read.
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
DEFAULT_MEDIA_DIR = "local/media"
DEFAULT_DETECTION_DIR = "local/detection"
DEFAULT_BUFFER_DIR = "local/buffer"
DEFAULT_GO2RTC_HOST = "127.0.0.1"
DEFAULT_GO2RTC_RTSP_PORT = 8554


@dataclass(frozen=True)
class VisionConfig:
    db_host: str = "127.0.0.1"
    db_port: int = 5433
    db_name: str = "sampati"
    db_user: str = "sampati_vision"
    db_password: str = field(default="", repr=False)
    media_dir: Path = ROOT_DIR / DEFAULT_MEDIA_DIR
    detection_dir: Path = ROOT_DIR / DEFAULT_DETECTION_DIR
    go2rtc_host: str = DEFAULT_GO2RTC_HOST
    go2rtc_rtsp_port: int = DEFAULT_GO2RTC_RTSP_PORT
    buffer_dir: Path = ROOT_DIR / DEFAULT_BUFFER_DIR
    # The recorder, for the catch-up (D53). A view-only login; without it only the local buffer is used.
    recorder_host: str = ""
    recorder_user: str = ""
    recorder_password: str = field(default="", repr=False)

    def database_url(self) -> URL:
        return URL.create(
            "postgresql+asyncpg",
            username=self.db_user,
            password=self.db_password,
            host=self.db_host,
            port=self.db_port,
            database=self.db_name,
        )


def read_env_file(path: Path) -> dict[str, str]:
    """Plain KEY=VALUE lines. Comments and blank lines are skipped."""
    if not path.is_file():
        return {}
    values: dict[str, str] = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        text = line.strip()
        if not text or text.startswith("#") or "=" not in text:
            continue
        key, _, value = text.partition("=")
        values[key.strip()] = value.strip().strip("'\"")
    return values


def load_config(environ: Mapping[str, str] | None = None, env_file: Path | None = None) -> VisionConfig:
    """Real environment wins over the dev file."""
    merged = {**read_env_file(env_file or DEV_ENV_FILE), **(os.environ if environ is None else environ)}

    def get(name: str, default: str) -> str:
        return merged.get(PREFIX + name, default)

    media = Path(get("MEDIA_DIR", DEFAULT_MEDIA_DIR))
    detection = Path(get("DETECTION_DIR", DEFAULT_DETECTION_DIR))
    buffer = Path(get("BUFFER_DIR", DEFAULT_BUFFER_DIR))
    return VisionConfig(
        db_host=get("DB_HOST", "127.0.0.1"),
        db_port=int(get("DB_PORT", "5433")),
        db_name=get("DB_NAME", "sampati"),
        db_user=get("VISION_USER", "sampati_vision"),
        db_password=get("VISION_PASSWORD", ""),
        media_dir=media if media.is_absolute() else ROOT_DIR / media,
        detection_dir=detection if detection.is_absolute() else ROOT_DIR / detection,
        go2rtc_host=get("VISION_GO2RTC_HOST", DEFAULT_GO2RTC_HOST),
        go2rtc_rtsp_port=int(get("VISION_GO2RTC_RTSP_PORT", str(DEFAULT_GO2RTC_RTSP_PORT))),
        buffer_dir=buffer if buffer.is_absolute() else ROOT_DIR / buffer,
        recorder_host=get("RECORDER_HOST", ""),
        recorder_user=get("RECORDER_USER", ""),
        recorder_password=get("RECORDER_PASSWORD", ""),
    )
