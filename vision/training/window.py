"""Collection windows for training pictures (D48): when a camera saves cut-outs and how often."""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import datetime


@dataclass(frozen=True)
class Collection:
    collection_id: uuid.UUID
    camera_id: uuid.UUID
    starts_at: datetime
    ends_at: datetime
    every_seconds: int
    max_pictures: int


def is_open(collection: Collection, now: datetime) -> bool:
    """Inside the window: from the start (included) to the end (left out)."""
    return collection.starts_at <= now < collection.ends_at


def is_due(last: datetime | None, now: datetime, every_seconds: int) -> bool:
    """True when nothing was saved yet or the last save is at least `every_seconds` old."""
    return last is None or (now - last).total_seconds() >= every_seconds


def room_left(collection: Collection, saved: int) -> int:
    return max(0, collection.max_pictures - saved)
