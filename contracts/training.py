"""Training pictures (D48): where the cut-outs live and the shapes both backend and vision use.

A sample is one person cut-out (unblurred, Owner only, deleted after `training.keep_days`). Its box
says where the person sits inside the cut-out, as fractions of the cut-out, and, for camera samples,
where they stood in the camera picture. Nothing here names or identifies a person.
"""

from __future__ import annotations

import os
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict

TRAINING_DIR_ENV = "SAMPATI_TRAINING_DIR"

LabelValue = Literal["yes", "no", "unsure"]
CheckStatus = Literal["pending", "done", "failed"]
SampleSource = Literal["camera", "upload"]


def training_root(project_root: Path) -> Path:
    """The folder of every collection: `local/training` unless SAMPATI_TRAINING_DIR says otherwise."""
    return Path(os.environ.get(TRAINING_DIR_ENV, str(project_root / "local" / "training"))).resolve()


class _Frozen(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


class Rect(_Frozen):
    x1: float
    y1: float
    x2: float
    y2: float


class SampleBox(_Frozen):
    cut: Rect  # the person inside the cut-out
    frame: Rect | None = None  # the person in the camera picture; None for uploads


class LevelScore(_Frozen):
    """How one item does at one confidence level, over the marked pictures."""

    level: float
    right: int
    missed: int  # said missing when it was worn
    false_alarms: int  # said worn when it was missing


class ItemAccuracy(_Frozen):
    item_id: str
    name: str
    marked: int  # pictures marked Yes or No for this item (Can't tell is left out)
    now: LevelScore  # at the level in use now
    best: LevelScore  # at the level with the most right answers


class CheckResult(_Frozen):
    current_level: float
    pictures: int  # marked pictures that could be read
    items: list[ItemAccuracy]
    # One level for every item, because the safety kit check has one site level (ppe.min_score).
    best_level: float
    best_right: int
    best_marked: int
