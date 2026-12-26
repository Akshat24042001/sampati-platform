"""Admin "Test now" (D38): one picture from go2rtc, people found, each checked for the chosen items.

The answer is a picture (heads blurred, people boxed and numbered, a tick or a cross per item) in
`local/ppe-test/<test id>.jpg` and a small result (person number -> item -> present) saved on the
test row. Only the newest few pictures are kept. No identity: people are numbered in this picture only.
"""

from __future__ import annotations

import logging
import os
import urllib.request
import uuid
from collections.abc import Sequence
from pathlib import Path
from typing import Any

import cv2
import numpy as np
from numpy.typing import NDArray

from contracts.vision import Box
from vision.blur import blur_heads, save_jpeg
from vision.config import ROOT_DIR
from vision.detect.base import Detector
from vision.detect.person_filter import look
from vision.ppe.checker import Person, check_people
from vision.ppe.hub import PpeHub
from vision.ppe.items import PpeItem

log = logging.getLogger(__name__)

DEFAULT_TEST_DIR = ROOT_DIR / "local" / "ppe-test"
GO2RTC_API_PORT = 1984
FRAME_TIMEOUT_SECONDS = 10.0
KEEP_PICTURES = 20
PRESENT_COLOUR = (46, 160, 67)
MISSING_COLOUR = (240, 120, 20)
BOX_COLOUR = (255, 255, 255)
DARK = (20, 20, 20)
FONT = cv2.FONT_HERSHEY_SIMPLEX
REFERENCE_WIDTH = 640


class TrialError(Exception):
    """A plain message for the admin."""


def trial_dir() -> Path:
    return Path(os.environ.get("SAMPATI_PPE_TEST_DIR", str(DEFAULT_TEST_DIR)))


def frame_url(host: str, camera_id: uuid.UUID) -> str:
    return f"http://{host}:{GO2RTC_API_PORT}/api/frame.jpeg?src={camera_id}"


def grab_frame(host: str, camera_id: uuid.UUID) -> NDArray[np.uint8]:
    """One RGB picture from the go2rtc restream (loopback, no login in the address)."""
    try:
        with urllib.request.urlopen(frame_url(host, camera_id), timeout=FRAME_TIMEOUT_SECONDS) as reply:
            body = reply.read()
    except OSError as exc:
        raise TrialError("Could not get a picture from this camera.") from exc
    decoded = cv2.imdecode(np.frombuffer(body, dtype=np.uint8), cv2.IMREAD_COLOR)
    if decoded is None:
        raise TrialError("The camera picture could not be read.")
    return np.asarray(cv2.cvtColor(decoded, cv2.COLOR_BGR2RGB), dtype=np.uint8)


def _mark(img: NDArray[np.uint8], x: int, y: int, size: int, present: bool, line: int) -> None:
    """A tick or a cross in a coloured square, drawn with lines (the font has neither)."""
    colour = PRESENT_COLOUR if present else MISSING_COLOUR
    cv2.rectangle(img, (x, y - size), (x + size, y), colour, -1)
    pad = max(2, size // 5)
    if present:
        mid = (x + size // 2 - pad // 2, y - pad)
        cv2.line(img, (x + pad, y - size // 2), mid, BOX_COLOUR, line, cv2.LINE_AA)
        cv2.line(img, mid, (x + size - pad, y - size + pad), BOX_COLOUR, line, cv2.LINE_AA)
    else:
        cv2.line(img, (x + pad, y - size + pad), (x + size - pad, y - pad), BOX_COLOUR, line, cv2.LINE_AA)
        cv2.line(img, (x + pad, y - pad), (x + size - pad, y - size + pad), BOX_COLOUR, line, cv2.LINE_AA)


def draw_result(
    image: NDArray[np.uint8],
    people: Sequence[Person],
    results: dict[int, dict[str, bool]],
    items: Sequence[PpeItem],
    heads: Sequence[Box] = (),
    blur: bool = True,
) -> NDArray[np.uint8]:
    """Heads blurred, each person boxed and numbered, then one tick or cross line per item."""
    out = blur_heads(image, [*(p.box for p in people), *heads]) if blur else image.copy()
    height, width = out.shape[:2]
    scale = max(1.0, width / REFERENCE_WIDTH)
    line = max(1, round(2 * scale))
    font = 0.5 * scale
    step = round(22 * scale)
    for number, person in enumerate(people, start=1):
        box = person.box
        x1, y1 = round(box.x1 * width), round(box.y1 * height)
        cv2.rectangle(out, (x1, y1), (round(box.x2 * width), round(box.y2 * height)), BOX_COLOUR, line)
        rows = [(str(number), None)] + [
            (i.name, results.get(person.track_id, {}).get(i.item_id)) for i in items
        ]
        for row, (text, present) in enumerate(rows):
            y = min(height - 4, y1 + step * (row + 1))
            (tw, th), _ = cv2.getTextSize(text, FONT, font, line)
            cv2.rectangle(out, (x1, y - th - 4), (x1 + tw + step + 8, y + 4), DARK, -1)
            if present is not None:
                _mark(out, x1 + 2, y, th, present, max(1, line - 1))
            cv2.putText(out, text, (x1 + step, y), FONT, font, BOX_COLOUR, max(1, line - 1), cv2.LINE_AA)
    return out


def _prune(directory: Path) -> None:
    pictures = sorted(directory.glob("*.jpg"), key=lambda p: p.stat().st_mtime, reverse=True)
    for old in pictures[KEEP_PICTURES:]:
        old.unlink(missing_ok=True)


def run_trial(
    hub: PpeHub,
    person_detector: Detector,
    image: NDArray[np.uint8],
    items: Sequence[PpeItem],
    out_path: Path,
) -> dict[str, Any]:
    """Worker thread: people, kit check, picture. The returned result names no one."""
    if not items:
        raise TrialError("Choose at least one item.")
    seen = look(person_detector, image)
    found = seen.people[: hub.settings.max_people]
    people = [Person(n, d.box, ()) for n, d in enumerate(found)]
    chosen = tuple(items)
    results = check_people(hub, image, people, chosen) if people else {}
    if results is None:
        raise TrialError("The safety kit model is not available on this computer.")
    save_jpeg(draw_result(image, people, results, chosen, seen.heads, seen.blur), out_path)
    _prune(out_path.parent)
    return {
        "people": [
            {"number": n, "items": results.get(p.track_id, {})} for n, p in enumerate(people, start=1)
        ],
    }
