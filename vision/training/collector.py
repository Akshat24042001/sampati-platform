"""Saves training cut-outs while a collection window is open (D48).

`observe` runs on each camera's live loop and only hands JPEG writes to one worker thread, so the
live loop never waits. Rows for the saved files wait in memory until the poll writes them. The
cut-outs are unblurred by the Owner's decision (D48); they are written only to the training folder.
"""

from __future__ import annotations

import logging
import threading
import uuid
from collections.abc import Callable, Sequence
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

import numpy as np
from numpy.typing import NDArray

from contracts.training import Rect, SampleBox
from contracts.vision import Box, Track, ZoneDef
from vision.blur import save_jpeg
from vision.training.cutout import cut_out
from vision.training.window import Collection, is_due, is_open, room_left
from vision.zones.geometry import person_in_zone

log = logging.getLogger(__name__)

DEFAULT_MAX_PEOPLE = 4  # training.max_people_per_picture, copied from docs/SETTINGS.md


@dataclass(frozen=True)
class SampleRow:
    sample_id: uuid.UUID
    collection_id: uuid.UUID
    camera_id: uuid.UUID
    taken_at: datetime
    path: str  # relative to the training folder
    box: SampleBox
    zone_key: uuid.UUID | None


def biggest(tracks: Sequence[Track], cap: int) -> list[Track]:
    """Largest people first (they are the clearest), at most `cap`."""
    return sorted(tracks, key=lambda t: (t.box.x2 - t.box.x1) * (t.box.y2 - t.box.y1), reverse=True)[:cap]


def zone_of(box: Box, zones: Sequence[ZoneDef]) -> uuid.UUID | None:
    return next((uuid.UUID(z.zone_id) for z in zones if person_in_zone(box, z)), None)


class Collector:
    def __init__(self, root: Path, now: Callable[[], datetime] = lambda: datetime.now(UTC)) -> None:
        self._root = root
        self._now = now
        self._lock = threading.Lock()
        self._open: dict[uuid.UUID, list[Collection]] = {}
        self._saved: dict[uuid.UUID, int] = {}
        self._last: dict[uuid.UUID, datetime] = {}
        self._rows: list[SampleRow] = []
        self.max_people = DEFAULT_MAX_PEOPLE
        self._executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="training")

    def update(self, collections: Sequence[Collection], saved: dict[uuid.UUID, int], max_people: int) -> None:
        """From the poll: open collections and pictures already saved (rows still waiting are added)."""
        with self._lock:
            waiting: dict[uuid.UUID, int] = {}
            for row in self._rows:
                waiting[row.collection_id] = waiting.get(row.collection_id, 0) + 1
            self._open = {}
            for c in collections:
                self._open.setdefault(c.camera_id, []).append(c)
            self._saved = {
                c.collection_id: saved.get(c.collection_id, 0) + waiting.get(c.collection_id, 0)
                for c in collections
            }
            self.max_people = max_people

    def observe(
        self,
        camera_id: uuid.UUID,
        ts: datetime,
        image: NDArray[np.uint8],
        tracks: Sequence[Track],
        zones: Sequence[ZoneDef],
    ) -> int:
        """Save cut-outs for every open collection of this camera that is due. Returns how many."""
        now = self._now()
        jobs: list[tuple[Collection, list[Track]]] = []
        with self._lock:
            for c in self._open.get(camera_id, []):
                room = room_left(c, self._saved.get(c.collection_id, 0))
                if not tracks or not room or not is_open(c, now):
                    continue
                if not is_due(self._last.get(c.collection_id), now, c.every_seconds):
                    continue
                people = biggest(tracks, min(room, self.max_people))
                self._last[c.collection_id] = now
                self._saved[c.collection_id] = self._saved.get(c.collection_id, 0) + len(people)
                jobs.append((c, people))
        for collection, people in jobs:
            self._executor.submit(self._write, collection, ts, image, people, list(zones))
        return sum(len(p) for _, p in jobs)

    def _write(
        self, c: Collection, ts: datetime, image: NDArray[np.uint8], people: list[Track], zones: list[ZoneDef]
    ) -> None:
        for track in people:
            sample_id = uuid.uuid4()
            rel = f"{c.collection_id}/{sample_id}.jpg"
            picture, cut = cut_out(image, track.box)
            frame = track.box
            try:
                save_jpeg(picture, self._root / rel)
            except OSError:
                log.exception("training picture not saved for collection %s", c.collection_id)
                continue
            box = SampleBox(cut=cut, frame=Rect(x1=frame.x1, y1=frame.y1, x2=frame.x2, y2=frame.y2))
            row = SampleRow(sample_id, c.collection_id, c.camera_id, ts, rel, box, zone_of(frame, zones))
            with self._lock:
                self._rows.append(row)

    def drain(self) -> list[SampleRow]:
        with self._lock:
            rows, self._rows = self._rows, []
            return rows

    def wait_idle(self) -> None:
        self._executor.submit(lambda: None).result()

    def close(self) -> None:
        self._executor.shutdown(wait=False, cancel_futures=True)
