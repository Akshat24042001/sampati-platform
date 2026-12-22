"""Replacing files the API may be reading at the same moment.

On Windows a rename onto a file another process has open fails with PermissionError (WinError 5).
The reader holds it only for a moment, so a few short retries almost always succeed; when they do
not, the new file is dropped (the next one comes soon) and the caller logs it quietly.
"""

from __future__ import annotations

import os
import time
from pathlib import Path

REPLACE_TRIES = 5
REPLACE_WAIT_SECONDS = 0.02


def replace_retrying(
    temp: Path, target: Path, tries: int = REPLACE_TRIES, wait: float = REPLACE_WAIT_SECONDS
) -> bool:
    """Move `temp` onto `target`. False (and `temp` removed) when the target stayed locked."""
    for attempt in range(tries):
        try:
            os.replace(temp, target)
            return True
        except PermissionError:
            if attempt < tries - 1:
                time.sleep(wait)
    temp.unlink(missing_ok=True)
    return False
