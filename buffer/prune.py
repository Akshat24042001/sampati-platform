"""Delete old buffer files: by age first, then oldest first while free disk is under the limit."""

from __future__ import annotations

import logging
from collections.abc import Callable
from datetime import datetime, timedelta
from pathlib import Path

from buffer.segments import EXTENSION

log = logging.getLogger(__name__)

GB = 1024**3
FreeBytes = Callable[[Path], int]


def _files(root: Path) -> list[Path]:
    """Every segment, oldest first by modified time."""
    return sorted(root.glob(f"*/*{EXTENSION}"), key=lambda p: (p.stat().st_mtime, p.name))


def _delete(path: Path) -> bool:
    try:
        path.unlink()
    except OSError:
        log.warning("Could not delete a buffer file (still open?)")
        return False
    return True


def prune(root: Path, keep_hours: int, min_free_gb: int, now: datetime, free_bytes: FreeBytes) -> int:
    """Return how many files were deleted. The newest file of each camera is being written: kept."""
    if not root.is_dir():
        return 0
    files = _files(root)
    newest = {
        max((f for f in files if f.parent == d), key=lambda p: p.stat().st_mtime)
        for d in {f.parent for f in files}
    }
    cutoff = (now - timedelta(hours=keep_hours)).timestamp()
    deleted = 0
    for path in files:
        if path in newest or path.stat().st_mtime >= cutoff:
            continue
        deleted += _delete(path)
    for path in _files(root):
        if free_bytes(root) >= min_free_gb * GB:
            break
        if path not in newest:
            deleted += _delete(path)
    return deleted
