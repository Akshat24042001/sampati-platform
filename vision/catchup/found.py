"""An alert found late, and its plain JSON form for the saved progress of a job (D53)."""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any

from sqlalchemy import DateTime, Uuid

from contracts.db import tables as t
from vision.strip import StripPicture


@dataclass
class Found:
    """One alert found late, with its pictures and repeats."""

    row: dict[str, Any]
    snapshot: str | None
    strip: list[StripPicture] = field(default_factory=list)
    saved: bool = False  # its row is in the database
    noted: bool = False  # named in the saved progress, so its pictures must stay
    changed: bool = False  # repeats counted after it was saved

    @property
    def key(self) -> tuple[str, str]:
        return str(self.row["rule_key"]), str(self.row["subject_id"])


def _plain(value: Any) -> Any:
    if isinstance(value, datetime):
        return value.isoformat()
    return str(value) if isinstance(value, uuid.UUID) else value


def _typed(name: str, value: Any) -> Any:
    kind = t.incidents.c[name].type
    if value is not None and isinstance(kind, DateTime):
        return datetime.fromisoformat(value)
    return uuid.UUID(value) if value is not None and isinstance(kind, Uuid) else value


def dump_found(found: Found, *, saved: bool) -> dict[str, Any]:
    return {
        "row": {k: _plain(v) for k, v in found.row.items()},
        "snapshot": found.snapshot,
        "strip": [[p.path, p.position, p.taken_at.isoformat()] for p in found.strip],
        "saved": saved,
    }


def load_found(item: dict[str, Any]) -> Found:
    row = {k: _typed(k, v) for k, v in item["row"].items()}
    strip = [StripPicture(path, at, datetime.fromisoformat(taken)) for path, at, taken in item["strip"]]
    return Found(row, item["snapshot"], strip, saved=item["saved"], noted=True)
