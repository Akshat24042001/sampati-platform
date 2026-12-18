"""ByteTrack from the `trackers` package, behind our normalised-box interface."""

from __future__ import annotations

import logging
from collections.abc import Sequence

import numpy as np
import supervision as sv
from trackers import ByteTrackTracker as _LibByteTrack

from contracts.vision import Box, Detection, Track

logger = logging.getLogger(__name__)


def _clamp(value: float) -> float:
    return min(1.0, max(0.0, value))


class ByteTrackTracker:
    """Defaults are the library's own; they become settings later."""

    def __init__(
        self,
        lost_track_buffer: int = 30,
        frame_rate: float = 30.0,
        track_activation_threshold: float = 0.7,
        minimum_consecutive_frames: int = 2,
        minimum_iou_threshold: float = 0.1,
        high_conf_det_threshold: float = 0.6,
    ) -> None:
        self._tracker = _LibByteTrack(
            lost_track_buffer=lost_track_buffer,
            frame_rate=frame_rate,
            track_activation_threshold=track_activation_threshold,
            minimum_consecutive_frames=minimum_consecutive_frames,
            minimum_iou_threshold=minimum_iou_threshold,
            high_conf_det_threshold=high_conf_det_threshold,
        )

    def update(self, detections: Sequence[Detection], frame_width: int, frame_height: int) -> list[Track]:
        scale = np.array([frame_width, frame_height, frame_width, frame_height], dtype=np.float64)
        xyxy = np.array(
            [[d.box.x1, d.box.y1, d.box.x2, d.box.y2] for d in detections], dtype=np.float64
        ).reshape(-1, 4)
        conf = np.array([d.confidence for d in detections], dtype=np.float64)
        result = self._tracker.update(sv.Detections(xyxy=xyxy * scale, confidence=conf))
        return self._to_tracks(result, scale)

    @staticmethod
    def _to_tracks(result: sv.Detections, scale: np.ndarray) -> list[Track]:
        tracks: list[Track] = []
        if result.tracker_id is None or result.confidence is None:
            return tracks
        norm = result.xyxy / scale
        for row, tid, score in zip(norm, result.tracker_id, result.confidence, strict=True):
            if tid < 0:  # not yet confirmed as a track
                continue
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
