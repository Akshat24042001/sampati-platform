"""Detection view frames written by vision (blueprint 3.4): where they are and whether they are fresh.

A frame older than the camera's read timeout plus the vision heartbeat is stale. Stale is never shown.
"""

from __future__ import annotations

import os
import time
import uuid
from pathlib import Path

from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.modules.settings import service as settings_service
from contracts.vision import VISION_HEARTBEAT_SECONDS

READ_TIMEOUT_KEY = "camera.read_timeout_seconds"
DEFAULT_DIR = Path(__file__).resolve().parents[4] / "local" / "detection"


def detection_dir() -> Path:
    return Path(os.environ.get("SAMPATI_DETECTION_DIR", str(DEFAULT_DIR)))


def frame_path(camera_id: uuid.UUID) -> Path:
    return detection_dir() / f"{camera_id}.jpg"


def frame_age(path: Path) -> float | None:
    """Seconds since the file was written, or None when there is no frame."""
    try:
        return max(0.0, time.time() - path.stat().st_mtime)
    except FileNotFoundError:
        return None


async def stale_after(session: AsyncSession, site_id: uuid.UUID, camera_id: uuid.UUID) -> float:
    value, _source = await settings_service.effective(session, site_id, READ_TIMEOUT_KEY, camera_id)
    return float(value or 0) + VISION_HEARTBEAT_SECONDS


def is_fresh(age: float | None, limit: float) -> bool:
    return age is not None and age <= limit
