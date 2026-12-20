"""Segment rules: when to start a new file, and what it is called. Pure, no video code."""

from __future__ import annotations

from datetime import datetime
from pathlib import Path

SEGMENT_SECONDS = 60.0  # blueprint 3.5 rule 2: one-minute files
EXTENSION = ".mkv"  # Matroska stays playable after a crash; MP4 without its end index does not (D32)
NAME_FORMAT = "%Y%m%d-%H%M"


def should_cut(is_key_frame: bool, packet_seconds: float, segment_start_seconds: float | None) -> bool:
    """Start a file on the first key frame at or after one minute (or on the first key frame at all)."""
    if not is_key_frame:
        return False
    return segment_start_seconds is None or packet_seconds - segment_start_seconds >= SEGMENT_SECONDS


def segment_path(root: Path, camera_id: str, started: datetime) -> Path:
    return root / camera_id / f"{started.strftime(NAME_FORMAT)}{EXTENSION}"
