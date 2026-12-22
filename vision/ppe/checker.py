"""One camera's safety kit check: every few seconds, the people standing in watched zones.

`observe` runs on the live loop and only hands work to the hub's worker thread (skipped while this
camera's last check still runs). The result is a count per zone per item of people missing it, with
None (Unknown) while the camera cannot see, before the first result, or when the result is old.
"""

from __future__ import annotations

import logging
import threading
from collections.abc import Collection, Mapping, Sequence
from concurrent.futures import Future
from dataclasses import dataclass
from datetime import datetime

import numpy as np
from numpy.typing import NDArray

from contracts.vision import Box, Track, ZoneDef
from vision.ppe.hub import PpeHub
from vision.ppe.items import PpeItem
from vision.ppe.judge import KitMemory, person_crop, present_items
from vision.zones.geometry import point_in_polygon

log = logging.getLogger(__name__)

STALE_CHECKS = 3  # a result older than this many check intervals is Unknown

# zone id -> item set -> people missing at least one item of the set (None is Unknown)
KitCounts = dict[str, dict[frozenset[str], int | None]]


@dataclass(frozen=True)
class Person:
    track_id: int
    box: Box
    zone_ids: tuple[str, ...]


def people_in(tracks: Sequence[Track], zones: Sequence[ZoneDef], cap: int) -> list[Person]:
    """People whose feet are in one of `zones`, biggest first (they are the clearest), at most `cap`."""
    found: list[Person] = []
    for track in tracks:
        inside = tuple(z.zone_id for z in zones if point_in_polygon(track.box.foot, z.polygon))
        if inside:
            found.append(Person(track.track_id, track.box, inside))
    found.sort(key=lambda p: (p.box.y2 - p.box.y1) * (p.box.x2 - p.box.x1), reverse=True)
    return found[:cap]


def check_people(
    hub: PpeHub, image: NDArray[np.uint8], people: Sequence[Person], items: tuple[PpeItem, ...]
) -> dict[int, dict[str, bool]] | None:
    """Worker thread: per person, per item, present or not. None when the model is not available."""
    model = hub.model()
    if model is None:
        return None
    detector, tokenizer = model
    prompt = hub.prompt(items, tokenizer)
    min_score = hub.settings.min_score
    results: dict[int, dict[str, bool]] = {}
    for person in people:
        crop = person_crop(image, person.box)
        hits = detector.detect(crop.image, prompt, min_score)
        results[person.track_id] = present_items(hits, crop, items, min_score)
    return results


class PpeChecker:
    def __init__(self, hub: PpeHub) -> None:
        self._hub = hub
        self._lock = threading.Lock()
        self._memory = KitMemory()
        self._generation = 0
        self._busy = False
        self._last_start: datetime | None = None
        self._result_ts: datetime | None = None
        self._people: list[Person] = []
        self._items: tuple[PpeItem, ...] = ()

    def reset(self) -> None:
        """The camera cannot see: forget everything; a check still running is thrown away."""
        with self._lock:
            self._generation += 1
            self._memory.clear()
            self._result_ts, self._people, self._last_start = None, [], None

    def observe(
        self,
        ts: datetime,
        image: NDArray[np.uint8],
        tracks: Sequence[Track],
        zones: Sequence[ZoneDef],
        watched: frozenset[str],
    ) -> bool:
        """Start a check when one is due and none is running. True when one was started."""
        items = self._hub.enabled_items
        targets = [z for z in zones if z.zone_id in watched]
        if not targets or not items or self._busy:
            return False
        if self._last_start is not None and (ts - self._last_start).total_seconds() < self._hub.interval():
            return False
        people = people_in(tracks, targets, self._hub.settings.max_people)
        self._last_start = ts
        if not people:
            self._store(self._generation, ts, people, items, {})
            return True
        self._busy = True
        future = self._hub.submit(check_people, self._hub, image, people, items)
        generation = self._generation
        future.add_done_callback(lambda f: self._done(f, generation, ts, people, items))
        return True

    def _done(
        self,
        future: Future[dict[int, dict[str, bool]] | None],
        generation: int,
        ts: datetime,
        people: list[Person],
        items: tuple[PpeItem, ...],
    ) -> None:
        self._busy = False
        try:
            results = future.result()
        except Exception:
            log.exception("safety kit check failed")
            return
        if results is not None:
            self._store(generation, ts, people, items, results)

    def _store(
        self,
        generation: int,
        ts: datetime,
        people: list[Person],
        items: tuple[PpeItem, ...],
        results: dict[int, dict[str, bool]],
    ) -> None:
        with self._lock:
            if generation != self._generation:
                return
            self._memory.update(results)
            self._result_ts, self._people, self._items = ts, people, items

    def counts(self, now: datetime, wanted: Mapping[str, Collection[frozenset[str]]]) -> KitCounts:
        """Per zone and item set (from the kit rules): people missing at least one item of the set.

        An empty set means every item checked. None (Unknown) when there is no fresh result or an item
        of the set was not checked (switched off or added since).
        """
        with self._lock:
            fresh = self._fresh(now)
            checked = frozenset(i.item_id for i in self._items)
            out: KitCounts = {}
            for zone_id, sets in wanted.items():
                out[zone_id] = {}
                for item_set in sets:
                    chosen = item_set or checked
                    if not fresh or not chosen or not chosen <= checked:
                        out[zone_id][item_set] = None
                        continue
                    out[zone_id][item_set] = sum(
                        1
                        for p in self._people
                        if zone_id in p.zone_ids and any(self._memory.missing(p.track_id, i) for i in chosen)
                    )
            return out

    def _fresh(self, now: datetime) -> bool:
        if self._result_ts is None:
            return False
        return (now - self._result_ts).total_seconds() <= STALE_CHECKS * self._hub.interval()

    def labels(self, now: datetime) -> dict[int, list[str]]:
        """Track id -> names of the items it is missing, for the detection view only (never stored)."""
        with self._lock:
            out: dict[int, list[str]] = {}
            if not self._fresh(now):
                return out
            for person in self._people:
                names = [i.name for i in self._items if self._memory.missing(person.track_id, i.item_id)]
                if names:
                    out[person.track_id] = names
            return out
