from __future__ import annotations

from contracts.vision import Box, Detection
from vision.track.base import Tracker
from vision.track.bytetrack import ByteTrackTracker
from vision.track.fake import FakeTracker

W, H = 640, 480


def det(x1: float, y1: float, x2: float, y2: float, conf: float = 0.9) -> Detection:
    return Detection(box=Box(x1=x1, y1=y1, x2=x2, y2=y2), confidence=conf)


def test_moving_box_keeps_one_id() -> None:
    tracker: Tracker = ByteTrackTracker()
    ids: set[int] = set()
    for i in range(50):
        x = 0.05 + i * 0.012
        ids.update(t.track_id for t in tracker.update([det(x, 0.3, x + 0.1, 0.7)], W, H))
    assert len(ids) == 1


def test_two_separated_people_keep_two_ids() -> None:
    tracker = ByteTrackTracker()
    seen: dict[str, set[int]] = {"a": set(), "b": set()}
    for i in range(30):
        dx = i * 0.005
        tracks = tracker.update(
            [det(0.05 + dx, 0.3, 0.15 + dx, 0.7), det(0.7 - dx, 0.3, 0.8 - dx, 0.7)], W, H
        )
        for t in tracks:
            seen["a" if t.box.x1 < 0.5 else "b"].add(t.track_id)
    assert len(seen["a"]) == 1
    assert len(seen["b"]) == 1
    assert seen["a"] != seen["b"]


def test_empty_input() -> None:
    tracker = ByteTrackTracker()
    assert tracker.update([], W, H) == []
    tracker.update([det(0.1, 0.1, 0.3, 0.5)], W, H)
    assert tracker.update([], W, H) == []
    tracker.reset()


def test_output_boxes_stay_in_unit_range() -> None:
    tracker = ByteTrackTracker()
    out = []
    for _ in range(5):
        out += tracker.update([det(0.9, 0.5, 1.0, 1.0), det(0.0, 0.0, 0.2, 0.3)], W, H)
    assert out
    for t in out:
        assert all(0.0 <= v <= 1.0 for v in (t.box.x1, t.box.y1, t.box.x2, t.box.y2))


def test_fake_tracker_stable_ids_and_new_ids() -> None:
    tracker = FakeTracker()
    first = tracker.update([det(0.1, 0.1, 0.3, 0.5), det(0.6, 0.1, 0.8, 0.5)], W, H)
    second = tracker.update([det(0.62, 0.1, 0.82, 0.5), det(0.11, 0.1, 0.31, 0.5)], W, H)
    assert [t.track_id for t in second] == [first[1].track_id, first[0].track_id]
    third = tracker.update([det(0.4, 0.6, 0.5, 0.9)], W, H)
    assert third[0].track_id not in {t.track_id for t in first}
    assert tracker.update([], W, H) == []
    tracker.reset()
    assert tracker.update([det(0.1, 0.1, 0.3, 0.5)], W, H)[0].track_id == first[0].track_id
