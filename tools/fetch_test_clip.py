"""Download supervision's people-walking test clip into tests/clips/ (gitignored)."""

from __future__ import annotations

import argparse
import hashlib
import logging
import shutil
import subprocess
import urllib.request
from pathlib import Path

logger = logging.getLogger("fetch_test_clip")

URL = "https://media.roboflow.com/supervision/video-examples/people-walking.mp4"
# md5 published by supervision 0.34.0 (assets/list.py, VideoAssets.PEOPLE_WALKING).
MD5 = "0574c053c8686c3f1dc0aa3743e45cb9"
CLIP_PATH = Path(__file__).resolve().parent.parent / "tests" / "clips" / "people-walking.mp4"


def md5_of(path: Path) -> str:
    """Hex md5 of a file."""
    return hashlib.md5(path.read_bytes(), usedforsecurity=False).hexdigest()


def download(dest: Path) -> None:
    """Fetch the clip with urllib, falling back to curl when Python's TLS store fails."""
    try:
        with urllib.request.urlopen(URL, timeout=60) as response, dest.open("wb") as out:
            shutil.copyfileobj(response, out)
    except OSError as error:
        logger.warning("urllib failed (%s), trying curl", error)
        subprocess.run(["curl", "-sS", "-L", "-o", str(dest), URL], check=True)


def fetch(dest: Path = CLIP_PATH) -> Path:
    """Make sure the clip exists with the right md5 and return its path."""
    dest.parent.mkdir(parents=True, exist_ok=True)
    if dest.exists() and md5_of(dest) == MD5:
        logger.info("already present: %s", dest)
        return dest
    download(dest)
    if md5_of(dest) != MD5:
        dest.unlink()
        raise RuntimeError("downloaded clip has the wrong md5")
    logger.info("saved %s", dest)
    return dest


def main() -> None:
    """Command line entry."""
    argparse.ArgumentParser(description=__doc__).parse_args()
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    fetch()


if __name__ == "__main__":
    main()
