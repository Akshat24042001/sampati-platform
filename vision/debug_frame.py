"""Detection view frames (blueprint 3.4): the frame the model checked, with boxes and zones burnt in.

Written to `local/detection/<camera id>.jpg` through a temp file and a rename, so a reader never sees half a
file. Heads are blurred first (blueprint 9); boxes carry no id, no name and no per-person label.
"""

from __future__ import annotations

import asyncio
import logging
import os
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any

import cv2
import numpy as np
from numpy.typing import NDArray

from contracts.vision import Box, Track, ZoneCount, ZoneDef, ZoneState
from vision.blur import blur_heads

log = logging.getLogger(__name__)

# State colours, RGB (same meaning as the screens: green, amber, red, grey).
STATE_COLOURS: dict[ZoneState, tuple[int, int, int]] = {
    ZoneState.COVERED: (46, 160, 67),
    ZoneState.SHORT: (230, 160, 20),
    ZoneState.EMPTY: (215, 58, 73),
    ZoneState.OVER_LIMIT: (230, 160, 20),
    ZoneState.UNKNOWN: (140, 140, 140),
    ZoneState.OFF: (140, 140, 140),
}
BOX_COLOUR = (255, 255, 255)
BAR_COLOUR = (20, 20, 20)
TEXT_COLOUR = (255, 255, 255)
ZONE_FILL_ALPHA = 0.22
BAR_HEIGHT = 26
FONT = cv2.FONT_HERSHEY_SIMPLEX
FONT_SCALE = 0.5


def detection_path(directory: Path, camera_id: object) -> Path:
    return directory / f"{camera_id}.jpg"


def _px(points: Sequence[tuple[float, float]], width: int, height: int) -> NDArray[np.int32]:
    return np.array([(round(x * width), round(y * height)) for x, y in points], dtype=np.int32)


def _count_text(zone: ZoneDef, count: ZoneCount | None) -> str:
    if count is None or count.count is None:
        return f"{zone.name}: can't see"
    return f"{zone.name}: {count.count}"


def render(
    image: NDArray[np.uint8],
    tracks: Sequence[Track],
    zones: Sequence[ZoneDef],
    counts: Sequence[ZoneCount],
    camera_name: str,
    when: datetime,
    max_width: int,
    blur: bool = True,
) -> NDArray[np.uint8]:
    """A new RGB image: shrunk to `max_width`, heads blurred, zones, boxes and the top bar drawn on."""
    height, width = image.shape[:2]
    if width > max_width:
        height = max(1, round(height * max_width / width))
        width = max_width
        image = np.asarray(cv2.resize(image, (width, height), interpolation=cv2.INTER_AREA), dtype=np.uint8)
    boxes: list[Box] = [t.box for t in tracks]
    out = blur_heads(image, boxes) if blur else image.copy()
    by_zone = {c.zone_id: c for c in counts}
    layer = out.copy()
    for zone in zones:
        state = by_zone[zone.zone_id].state if zone.zone_id in by_zone else ZoneState.UNKNOWN
        cv2.fillPoly(layer, [_px([(p.x, p.y) for p in zone.polygon], width, height)], STATE_COLOURS[state])
    out = np.asarray(cv2.addWeighted(layer, ZONE_FILL_ALPHA, out, 1 - ZONE_FILL_ALPHA, 0), dtype=np.uint8)
    for zone in zones:
        state = by_zone[zone.zone_id].state if zone.zone_id in by_zone else ZoneState.UNKNOWN
        poly = _px([(p.x, p.y) for p in zone.polygon], width, height)
        cv2.polylines(out, [poly], True, STATE_COLOURS[state], 2)
    for box in boxes:
        cv2.rectangle(
            out,
            (round(box.x1 * width), round(box.y1 * height)),
            (round(box.x2 * width), round(box.y2 * height)),
            BOX_COLOUR,
            2,
        )
    cv2.rectangle(out, (0, 0), (width, BAR_HEIGHT), BAR_COLOUR, -1)
    parts = [camera_name, when.strftime("%H:%M:%S"), *(_count_text(z, by_zone.get(z.zone_id)) for z in zones)]
    cv2.putText(out, "   ".join(parts), (6, BAR_HEIGHT - 8), FONT, FONT_SCALE, TEXT_COLOUR, 1, cv2.LINE_AA)
    return out


def write_jpeg(image: NDArray[np.uint8], path: Path, quality: int) -> None:
    """Encode an RGB image and replace `path` atomically."""
    params: list[Any] = [cv2.IMWRITE_JPEG_QUALITY, quality]
    ok, encoded = cv2.imencode(".jpg", cv2.cvtColor(image, cv2.COLOR_RGB2BGR), params)
    if not ok:
        raise OSError("could not encode the detection frame")
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_suffix(".tmp")
    temp.write_bytes(encoded.tobytes())
    os.replace(temp, path)


@dataclass
class DetectionWriter:
    """Writes one camera's detection frame. `submit` returns False when the last write is still running."""

    path: Path
    camera_name: str
    quality: int
    max_width: int
    blur: bool = True
    busy: bool = False

    def write(
        self,
        image: NDArray[np.uint8],
        tracks: Sequence[Track],
        zones: Sequence[ZoneDef],
        counts: Sequence[ZoneCount],
        when: datetime,
    ) -> None:
        try:
            frame = render(image, tracks, zones, counts, self.camera_name, when, self.max_width, self.blur)
            write_jpeg(frame, self.path, self.quality)
        except (OSError, cv2.error):
            log.exception("detection frame not written")

    def submit(
        self,
        image: NDArray[np.uint8],
        tracks: Sequence[Track],
        zones: Sequence[ZoneDef],
        counts: Sequence[ZoneCount],
        when: datetime,
    ) -> bool:
        """Draw and write in the thread pool. False (and nothing done) while the last write still runs."""
        if self.busy:
            return False
        self.busy = True
        future = asyncio.get_running_loop().run_in_executor(
            None, self.write, image, tracks, zones, counts, when
        )
        future.add_done_callback(self._release)
        return True

    def _release(self, _future: object) -> None:
        self.busy = False
