"""Vehicles and animals per zone, and people on foot where a vehicle is (use cases, phase 2).

Counts are smoothed like people counts, so one missed or wrong picture changes nothing. A camera that
cannot see gives Unknown, never 0. Only a zone's first camera counts it, so two cameras cannot open
and close each other's alerts.
"""

from __future__ import annotations

from collections.abc import Sequence
from datetime import datetime

from contracts.vision import Box, Thing, ZoneDef
from vision.measures.base import ThingCounts
from vision.zones.counter import MedianSmoother
from vision.zones.geometry import person_in_zone

# A driver: nearly all inside the vehicle's box, with feet well above its wheels. Somebody standing
# in front of a truck has their feet near the ground and is still counted.
DRIVER_INSIDE = 0.9
DRIVER_ABOVE_GROUND = 0.25
# A motorcycle rider would always count as "person near vehicle", so only these can endanger.
DANGER_LABELS = frozenset({"car", "bus", "truck"})


def is_driver(person: Box, vehicle: Box) -> bool:
    width = min(person.x2, vehicle.x2) - max(person.x1, vehicle.x1)
    height = min(person.y2, vehicle.y2) - max(person.y1, vehicle.y1)
    if width <= 0 or height <= 0:
        return False
    inside = (width * height) / ((person.x2 - person.x1) * (person.y2 - person.y1))
    high_up = person.y2 < vehicle.y2 - DRIVER_ABOVE_GROUND * (vehicle.y2 - vehicle.y1)
    return inside >= DRIVER_INSIDE and high_up


def raw_counts(people: Sequence[Box], things: Sequence[Thing], zone: ZoneDef) -> tuple[int, int, int]:
    """(vehicles, animals, people on foot while a vehicle is there) in one picture."""
    inside = [t for t in things if person_in_zone(t.box, zone)]
    vehicles = [t for t in inside if t.kind == "vehicle"]
    animals = len(inside) - len(vehicles)
    danger = [v.box for v in vehicles if v.label in DANGER_LABELS]
    on_foot = [p for p in people if person_in_zone(p, zone) and not any(is_driver(p, v) for v in danger)]
    return len(vehicles), animals, len(on_foot) if danger else 0


class ThingSet:
    def __init__(self, zones: Sequence[ZoneDef], smoothing: dict[str, float]) -> None:
        self._zones: dict[str, tuple[ZoneDef, tuple[MedianSmoother, ...]]] = {}
        self.set_zones(zones, smoothing)

    def set_zones(self, zones: Sequence[ZoneDef], smoothing: dict[str, float]) -> None:
        old = self._zones
        self._zones = {}
        for zone in zones:
            kept = old.get(zone.zone_id)
            if kept is not None and kept[0].polygon == zone.polygon:
                self._zones[zone.zone_id] = (zone, kept[1])
            else:
                window = smoothing[zone.zone_id]
                self._zones[zone.zone_id] = (zone, tuple(MedianSmoother(window) for _ in range(3)))

    def observe(self, ts: datetime, people: Sequence[Box], things: Sequence[Thing]) -> None:
        for zone, smoothers in self._zones.values():
            for smoother, count in zip(smoothers, raw_counts(people, things, zone), strict=True):
                smoother.add(ts, count)

    def reset(self) -> None:
        for _, smoothers in self._zones.values():
            for smoother in smoothers:
                smoother.clear()

    def counts(self, now: datetime) -> dict[str, ThingCounts]:
        out: dict[str, ThingCounts] = {}
        for zone_id, (_, smoothers) in self._zones.items():
            vehicles, animals, near = (s.value(now) for s in smoothers)
            if vehicles is not None and animals is not None and near is not None:
                out[zone_id] = ThingCounts(vehicles, animals, near)
        return out
