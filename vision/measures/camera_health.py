"""camera_health: 1.0 healthy, 0.0 not. A missing report counts as not healthy."""

from __future__ import annotations

from contracts.rules import RuleDef
from vision.measures.base import MeasureInput, register


class CameraHealthMeasure:
    name = "camera_health"

    def subjects(self, rule: RuleDef) -> tuple[str, ...]:
        return rule.camera_ids

    def value(self, rule: RuleDef, subject_id: str, inp: MeasureInput) -> float | None:
        health = inp.camera_health.get(subject_id)
        return 1.0 if health is not None and health.healthy else 0.0


register(CameraHealthMeasure())
