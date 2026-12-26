"""Detection view frames (blueprint 3.4): the frame the model checked, with boxes and zones burnt in.

Written to `local/detection/<camera id>.jpg` through a temp file and a rename, so a reader never sees half a
file. Heads are blurred first (blueprint 9); boxes carry no id and no name. The only label on a box is a
missing safety kit item ("No helmet") in a kit-watched zone (D34, D38), never stored.
"""

from __future__ import annotations

import asyncio
import logging
import time
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any

import cv2
import numpy as np
from numpy.typing import NDArray

from contracts.vision import Box, Track, ZoneCount, ZoneDef, ZoneState
from vision.blur import blur_heads
from vision.files import replace_retrying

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
LOCKED_WARN_SECONDS = 60.0  # at most one "file in use" warning per camera per minute
KIT_COLOUR = (240, 120, 20)  # orange: a person in a kit-watched zone missing an item (D38)
BAR_COLOUR = (20, 20, 20)
TEXT_COLOUR = (255, 255, 255)
ZONE_FILL_ALPHA = 0.22
STATE_WORDS: dict[ZoneState, str] = {
    ZoneState.COVERED: "Covered",
    ZoneState.SHORT: "Short",
    ZoneState.EMPTY: "Empty",
    ZoneState.OVER_LIMIT: "Too many",
    ZoneState.UNKNOWN: "Can't see",
    ZoneState.OFF: "Off",
}
# A restricted zone (nobody allowed) reads Clear when empty and Someone inside otherwise.
RESTRICTED_WORDS: dict[ZoneState, str] = {ZoneState.COVERED: "Clear", ZoneState.OVER_LIMIT: "Someone inside"}
FONT = cv2.FONT_HERSHEY_SIMPLEX
# Sizes are for a frame this wide; text and lines grow with the frame so they read at tile size.
REFERENCE_WIDTH = 640
BAR_HEIGHT = 40
BAR_FONT = 0.9
LABEL_FONT = 0.8
LINE_WIDTH = 3


def detection_path(directory: Path, camera_id: object) -> Path:
    return directory / f"{camera_id}.jpg"


def _px(points: Sequence[tuple[float, float]], width: int, height: int) -> NDArray[np.int32]:
    return np.array([(round(x * width), round(y * height)) for x, y in points], dtype=np.int32)


def _label(zone: ZoneDef, count: ZoneCount | None) -> str:
    if count is None or count.count is None:
        return f"{zone.name}: {STATE_WORDS[ZoneState.UNKNOWN]}"
    people = "1 person" if count.count == 1 else f"{count.count} people"
    if zone.max_people == 0 and count.state in RESTRICTED_WORDS:
        return f"{zone.name}: {RESTRICTED_WORDS[count.state]}"
    return f"{zone.name}: {people}, {STATE_WORDS[count.state]}"


def _tag(
    img: NDArray[np.uint8],
    text: str,
    origin: tuple[int, int],
    size: float,
    colour: tuple[int, int, int],
    line: int,
) -> None:
    """White text on a dark box, with a dot in the state colour, so it reads on any tint."""
    (w, h), _ = cv2.getTextSize(text, FONT, size, line)
    pad = max(4, round(h * 0.4))
    dot = h // 2 + 1
    x, y = origin
    cv2.rectangle(img, (x - pad, y - h - pad), (x + dot * 2 + pad * 2 + w, y + pad), BAR_COLOUR, -1)
    cv2.circle(img, (x + dot, y - h // 2), dot, colour, -1, cv2.LINE_AA)
    cv2.putText(img, text, (x + dot * 2 + pad, y), FONT, size, TEXT_COLOUR, line, cv2.LINE_AA)


def render(
    image: NDArray[np.uint8],
    tracks: Sequence[Track],
    zones: Sequence[ZoneDef],
    counts: Sequence[ZoneCount],
    camera_name: str,
    when: datetime,
    max_width: int,
    blur: bool = True,
    kit: Mapping[int, Sequence[str]] | None = None,
    heads: Sequence[Box] = (),
) -> NDArray[np.uint8]:
    """A new RGB image: shrunk to `max_width`, heads blurred, zones, boxes and the top bar drawn on."""
    height, width = image.shape[:2]
    if width > max_width:
        height = max(1, round(height * max_width / width))
        width = max_width
        image = np.asarray(cv2.resize(image, (width, height), interpolation=cv2.INTER_AREA), dtype=np.uint8)
    scale = max(1.0, width / REFERENCE_WIDTH)
    line = max(1, round(LINE_WIDTH * scale))
    bar = round(BAR_HEIGHT * scale)
    boxes: list[Box] = [*(t.box for t in tracks), *heads]  # blurred; only tracks get a box drawn
    out = blur_heads(image, boxes) if blur else image.copy()
    by_zone = {c.zone_id: c for c in counts}

    def state_of(zone: ZoneDef) -> ZoneState:
        return by_zone[zone.zone_id].state if zone.zone_id in by_zone else ZoneState.UNKNOWN

    polys = [_px([(p.x, p.y) for p in z.polygon], width, height) for z in zones]
    layer = out.copy()
    for zone, poly in zip(zones, polys, strict=True):
        cv2.fillPoly(layer, [poly], STATE_COLOURS[state_of(zone)])
    out = np.asarray(cv2.addWeighted(layer, ZONE_FILL_ALPHA, out, 1 - ZONE_FILL_ALPHA, 0), dtype=np.uint8)
    for zone, poly in zip(zones, polys, strict=True):
        cv2.polylines(out, [poly], True, STATE_COLOURS[state_of(zone)], line)
    for track in tracks:
        box = track.box
        corners = (
            (round(box.x1 * width), round(box.y1 * height)),
            (round(box.x2 * width), round(box.y2 * height)),
        )
        missing = (kit or {}).get(track.track_id)
        cv2.rectangle(out, corners[0], corners[1], KIT_COLOUR if missing else BOX_COLOUR, line)
        if missing:
            text = ", ".join(f"No {name.lower()}" for name in missing)
            _tag(
                out,
                text,
                (corners[0][0] + 4, max(bar + 4, corners[0][1] - 6)),
                LABEL_FONT * scale * 0.5,
                KIT_COLOUR,
                1,
            )
    for zone, poly in zip(zones, polys, strict=True):
        x = int(min(max(poly[:, 0].min() + 6 * scale, 4), width * 0.4))
        y = int(min(max(poly[:, 1].min() + 28 * scale, bar + 24 * scale), height - 6))
        _tag(
            out,
            _label(zone, by_zone.get(zone.zone_id)),
            (x, y),
            LABEL_FONT * scale * 0.6,
            STATE_COLOURS[state_of(zone)],
            max(1, line - 1),
        )
    cv2.rectangle(out, (0, 0), (width, bar), BAR_COLOUR, -1)
    people = "   ".join(_label(z, by_zone.get(z.zone_id)) for z in zones)
    head = f"{camera_name}   {when.strftime('%H:%M:%S')}   {people}"
    cv2.putText(
        out,
        head,
        (8, bar - round(11 * scale)),
        FONT,
        BAR_FONT * scale * 0.6,
        TEXT_COLOUR,
        max(1, line - 1),
        cv2.LINE_AA,
    )
    return out


def write_jpeg(image: NDArray[np.uint8], path: Path, quality: int) -> bool:
    """Encode an RGB image and replace `path` atomically. False when `path` stayed locked by a reader."""
    params: list[Any] = [cv2.IMWRITE_JPEG_QUALITY, quality]
    ok, encoded = cv2.imencode(".jpg", cv2.cvtColor(image, cv2.COLOR_RGB2BGR), params)
    if not ok:
        raise OSError("could not encode the detection frame")
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_suffix(".tmp")
    temp.write_bytes(encoded.tobytes())
    return replace_retrying(temp, path)


@dataclass
class DetectionWriter:
    """Writes one camera's detection frame. `submit` returns False when the last write is still running."""

    path: Path
    camera_name: str
    quality: int
    max_width: int
    blur: bool = True
    busy: bool = False
    _warned_at: float | None = None

    def write(
        self,
        image: NDArray[np.uint8],
        tracks: Sequence[Track],
        zones: Sequence[ZoneDef],
        counts: Sequence[ZoneCount],
        when: datetime,
        kit: Mapping[int, Sequence[str]] | None = None,
        heads: Sequence[Box] = (),
    ) -> None:
        try:
            frame = render(
                image, tracks, zones, counts, self.camera_name, when, self.max_width, self.blur, kit, heads
            )
            if not write_jpeg(frame, self.path, self.quality):
                self._locked()
        except (OSError, cv2.error):
            log.exception("detection frame not written")

    def _locked(self) -> None:
        """The API was reading the old frame: this one is skipped. At most one warning a minute."""
        now = time.monotonic()
        if self._warned_at is None or now - self._warned_at >= LOCKED_WARN_SECONDS:
            self._warned_at = now
            log.warning("detection frame for %s skipped: the file was in use", self.camera_name)
        else:
            log.debug("detection frame for %s skipped: the file was in use", self.camera_name)

    def submit(
        self,
        image: NDArray[np.uint8],
        tracks: Sequence[Track],
        zones: Sequence[ZoneDef],
        counts: Sequence[ZoneCount],
        when: datetime,
        kit: Mapping[int, Sequence[str]] | None = None,
        heads: Sequence[Box] = (),
    ) -> bool:
        """Draw and write in the thread pool. False (and nothing done) while the last write still runs."""
        if self.busy:
            return False
        self.busy = True
        future = asyncio.get_running_loop().run_in_executor(
            None, self.write, image, tracks, zones, counts, when, kit, heads
        )
        future.add_done_callback(self._release)
        return True

    def _release(self, _future: object) -> None:
        self.busy = False
