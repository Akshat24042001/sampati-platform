"""Deterministic tracker for tests: matches each box to the previous frame by highest IoU."""

from __future__ import annotations

from collections.abc import Sequence

from contracts.vision import Box, Detection, Track


def _iou(a: Box, b: Box) -> float:
    iw = min(a.x2, b.x2) - max(a.x1, b.x1)
    ih = min(a.y2, b.y2) - max(a.y1, b.y1)
    if iw <= 0 or ih <= 0:
        return 0.0
    inter = iw * ih
    union = (a.x2 - a.x1) * (a.y2 - a.y1) + (b.x2 - b.x1) * (b.y2 - b.y1) - inter
    return inter / union


class FakeTracker:
    """Greedy highest-IoU matching to the previous frame; unmatched boxes get a new id."""

    def __init__(self, min_iou: float = 0.1) -> None:
        self._min_iou = min_iou
        self._previous: list[Track] = []
        self._next_id = 1

    def update(self, detections: Sequence[Detection], frame_width: int, frame_height: int) -> list[Track]:
        pairs = sorted(
            (
                (_iou(t.box, d.box), ti, di)
                for ti, t in enumerate(self._previous)
                for di, d in enumerate(detections)
            ),
            key=lambda p: (-p[0], p[1], p[2]),
        )
        ids: dict[int, int] = {}
        used: set[int] = set()
        for score, ti, di in pairs:
            if score < self._min_iou:
                break
            if di in ids or ti in used:
                continue
            ids[di] = self._previous[ti].track_id
            used.add(ti)
        out: list[Track] = []
        for di, det in enumerate(detections):
            if di not in ids:
                ids[di] = self._next_id
                self._next_id += 1
            out.append(Track(track_id=ids[di], box=det.box, confidence=det.confidence))
        self._previous = out
        return out

    def reset(self) -> None:
        self._previous = []
        self._next_id = 1
