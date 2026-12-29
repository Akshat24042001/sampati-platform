"""Pure planning: which time was missed, which video covers it, and which parts need a close look."""

from __future__ import annotations

import uuid
from collections.abc import Iterator, Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Protocol

from contracts.vision import HealthReason
from vision.sources.base import Frame

# Two looks further apart than this do not prove the time between them was the same.
MAX_QUIET_BRIDGE = timedelta(seconds=10)


@dataclass(frozen=True, slots=True)
class Gap:
    camera_id: uuid.UUID
    start: datetime
    end: datetime


@dataclass(frozen=True, slots=True)
class Span:
    start: datetime
    end: datetime


@dataclass(frozen=True, slots=True)
class CatchupConfig:
    """Settings `recovery.*` (docs/SETTINGS.md section 10)."""

    enabled: bool = True
    min_gap_seconds: float = 30.0
    max_hours: float = 72.0
    load_percent: float = 50.0
    margin_seconds: float = 30.0


class RecordedVideo(Protocol):
    """Saved video of the cameras: the local buffer or the recorder."""

    name: str
    waited: float  # seconds spent waiting for the video so far, when this PC did no work

    def spans(self, camera_id: uuid.UUID, start: datetime, end: datetime) -> list[Span]:
        """Parts of start to end that have video, in time order, each a few minutes at most."""
        ...

    def prepare(self, camera_id: uuid.UUID, span: Span) -> None:
        """Get this span ready in the background, when getting it takes time. Never raises SourceError."""
        ...

    def frames(self, camera_id: uuid.UUID, span: Span, rate: float | None) -> Iterator[Frame]:
        """Pictures with their real time. `rate` a second, or None for key frames only (fast)."""
        ...


@dataclass(frozen=True, slots=True)
class Piece:
    """A stretch of the gap. No video means nobody can know what happened there."""

    span: Span
    video: RecordedVideo | None


@dataclass(frozen=True, slots=True)
class Look:
    """What the scout saw in one key frame."""

    ts: datetime
    reason: HealthReason | None
    people: int


def find_gaps(watermarks: Mapping[uuid.UUID, datetime], now: datetime, min_gap_seconds: float) -> list[Gap]:
    """Time since each camera's last checked picture. A camera never seen before has no gap."""
    least = timedelta(seconds=min_gap_seconds)
    return [Gap(cam, last, now) for cam, last in watermarks.items() if now - last > least]


def make_pieces(
    camera_id: uuid.UUID, start: datetime, end: datetime, sources: Sequence[RecordedVideo]
) -> list[Piece]:
    """Cover start to end with video, first source first; what is left has none."""
    if start >= end:
        return []
    if not sources:
        return [Piece(Span(start, end), None)]
    source, rest = sources[0], sources[1:]
    out: list[Piece] = []
    at = start
    for span in source.spans(camera_id, start, end):
        first, last = max(span.start, at), min(span.end, end)
        if first >= last:
            continue
        out += make_pieces(camera_id, at, first, rest)
        out.append(Piece(Span(first, last), source))
        at = last
    return out + make_pieces(camera_id, at, end, rest)


def join_small_holes(pieces: Sequence[Piece]) -> list[Piece]:
    """A moment without video between two files belongs to the file before it, as a short stall does live."""
    out: list[Piece] = []
    for at, piece in enumerate(pieces):
        small = piece.span.end - piece.span.start <= MAX_QUIET_BRIDGE
        between = out and out[-1].video is not None and at + 1 < len(pieces)
        if piece.video is None and small and between:
            out[-1] = Piece(Span(out[-1].span.start, piece.span.end), out[-1].video)
        else:
            out.append(piece)
    return out


def busy_spans(
    looks: Sequence[Look], margin_seconds: float, within: Span, frozen_seconds: float = 0.0
) -> list[Span]:
    """Around every key frame with a person, `margin_seconds` each side, joined and cut to `within`.

    A key frame that looks frozen gets a close look too, long enough to time a real freeze (D65).
    """
    out: list[Span] = []
    for look in looks:
        frozen = look.reason is HealthReason.FROZEN
        if look.people == 0 and not frozen:
            continue
        margin = timedelta(seconds=max(margin_seconds, frozen_seconds) if frozen else margin_seconds)
        first, last = max(look.ts - margin, within.start), min(look.ts + margin, within.end)
        if first >= last:
            continue
        if out and first <= out[-1].end:
            out[-1] = Span(out[-1].start, max(out[-1].end, last))
        else:
            out.append(Span(first, last))
    return out
