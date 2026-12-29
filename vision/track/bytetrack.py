"""ByteTrack from the `trackers` package, behind our normalised-box interface."""

from __future__ import annotations

import itertools
import logging
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Self

import numpy as np
import supervision as sv
from trackers import ByteTrackTracker as _LibByteTrack

from contracts.vision import Box, Detection, Track

logger = logging.getLogger(__name__)


# Numbers for people seen for the first time, far above any the library gives.
FIRST_SIGHT_ID = 1_000_000_000
HIGH_CONFIDENCE = 0.6  # the library's own first-pass level, never above the start score


@dataclass(frozen=True, slots=True)
class TrackConfig:
    """`track.*` settings. The registry holds the same defaults."""

    start_confidence: float = 0.6
    match_overlap: float = 0.1
    keep_lost_seconds: float = 2.0


def _clamp(value: float) -> float:
    return min(1.0, max(0.0, value))


class ByteTrackTracker:
    """Plain use keeps the library's defaults; a camera is built with `for_camera`."""

    def __init__(
        self,
        lost_track_buffer: int = 30,
        frame_rate: float = 30.0,
        track_activation_threshold: float = 0.7,
        minimum_consecutive_frames: int = 2,
        minimum_iou_threshold: float = 0.1,
        high_conf_det_threshold: float = 0.6,
        first_sight: float | None = None,
    ) -> None:
        """`first_sight`: a person this sure counts at once, under a number for this check only. The
        library itself gives a number only when two boxes in a row overlap."""
        self._first_sight = first_sight
        self._first_ids = itertools.count(FIRST_SIGHT_ID)
        self._tracker = _LibByteTrack(
            lost_track_buffer=lost_track_buffer,
            frame_rate=frame_rate,
            track_activation_threshold=track_activation_threshold,
            minimum_consecutive_frames=minimum_consecutive_frames,
            minimum_iou_threshold=minimum_iou_threshold,
            high_conf_det_threshold=high_conf_det_threshold,
        )

    @classmethod
    def for_camera(cls, config: TrackConfig, checks_per_second: float) -> Self:
        """A person counts from the first check that sees them well enough. At 2 checks a second somebody
        running moves too far for two boxes to overlap, so waiting for a second match lost them. A single
        wrong picture is still ignored: the counts are a middle value over several checks."""
        return cls(
            lost_track_buffer=max(1, round(config.keep_lost_seconds * checks_per_second)),
            track_activation_threshold=config.start_confidence,
            minimum_consecutive_frames=1,
            minimum_iou_threshold=config.match_overlap,
            high_conf_det_threshold=min(HIGH_CONFIDENCE, config.start_confidence),
            first_sight=config.start_confidence,
        )

    def update(self, detections: Sequence[Detection], frame_width: int, frame_height: int) -> list[Track]:
        scale = np.array([frame_width, frame_height, frame_width, frame_height], dtype=np.float64)
        xyxy = np.array(
            [[d.box.x1, d.box.y1, d.box.x2, d.box.y2] for d in detections], dtype=np.float64
        ).reshape(-1, 4)
        conf = np.array([d.confidence for d in detections], dtype=np.float64)
        result = self._tracker.update(sv.Detections(xyxy=xyxy * scale, confidence=conf))
        return self._to_tracks(result, scale)

    def _to_tracks(self, result: sv.Detections, scale: np.ndarray) -> list[Track]:
        tracks: list[Track] = []
        if result.tracker_id is None or result.confidence is None:
            return tracks
        norm = result.xyxy / scale
        for row, tid, score in zip(norm, result.tracker_id, result.confidence, strict=True):
            if tid < 0:  # not yet confirmed as a track
                if self._first_sight is None or score < self._first_sight:
                    continue
                tid = next(self._first_ids)
            x1, y1, x2, y2 = (_clamp(float(v)) for v in row)
            if x2 <= x1 or y2 <= y1:
                logger.debug("dropping degenerate track box for id %d", int(tid))
                continue
            tracks.append(
                Track(track_id=int(tid), box=Box(x1=x1, y1=y1, x2=x2, y2=y2), confidence=_clamp(float(score)))
            )
        return tracks

    def reset(self) -> None:
        self._tracker.reset()
