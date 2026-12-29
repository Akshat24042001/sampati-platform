"""Measure plugin interface and registry (blueprint 4.3). A new measure needs no engine change."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Protocol

from contracts.rules import RuleDef
from contracts.vision import AwareTime, CameraHealth, ZoneCount


@dataclass(frozen=True)
class ThingCounts:
    vehicles: int
    animals: int
    people_near_vehicle: int


@dataclass(frozen=True)
class MeasureInput:
    ts: AwareTime
    zone_counts: dict[str, ZoneCount] = field(default_factory=dict)
    camera_health: dict[str, CameraHealth] = field(default_factory=dict)
    # zone id -> the newest count, before the hold that keeps the screens steady; None is Unknown.
    fresh_counts: dict[str, int | None] = field(default_factory=dict)
    # zone id -> people not moving in it; missing or None is Unknown.
    still_counts: dict[str, int | None] = field(default_factory=dict)
    # rule id -> zone id -> people not moving, for rules with their own "not moving" values (D46).
    rule_still_counts: dict[str, dict[str, int | None]] = field(default_factory=dict)
    # zone id -> item set -> people missing at least one of them (D38); missing or None is Unknown.
    kit_counts: dict[str, dict[frozenset[str], int | None]] = field(default_factory=dict)
    # zone id -> vehicles and animals; missing is Unknown.
    thing_counts: dict[str, ThingCounts] = field(default_factory=dict)


class Measure(Protocol):
    name: str

    def subjects(self, rule: RuleDef) -> tuple[str, ...]:
        """Ids this rule watches (zones or cameras)."""
        ...

    def value(self, rule: RuleDef, subject_id: str, inp: MeasureInput) -> float | None:
        """Current number, or None when Unknown."""
        ...


class UnknownMeasureError(ValueError):
    pass


_REGISTRY: dict[str, Measure] = {}


def register(measure: Measure) -> None:
    _REGISTRY[measure.name] = measure


def get_measure(name: str) -> Measure:
    if name not in _REGISTRY:
        raise UnknownMeasureError(f"unknown measure: {name}")
    return _REGISTRY[name]
