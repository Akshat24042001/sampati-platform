"""The two passes find what live would have found, and never call missing video empty (D53)."""

from __future__ import annotations

import asyncio
import uuid
from collections.abc import Iterator, Sequence
from datetime import datetime
from pathlib import Path

import numpy as np

from contracts.rules import RuleDef
from vision.catchup.plan import Piece, Span, join_small_holes, make_pieces
from vision.catchup.scan import Scanner
from vision.catchup.store import CatchupStore
from vision.catchup.tests.fakes import CAMERA, ROOM, ZONE, MarkDetector, ScriptVideo, at, make_runner, rule
from vision.sources.base import Frame

HOUR = 3600.0


def scan(video: ScriptVideo, rules: Sequence[RuleDef], end: float, media: Path) -> CatchupStore:
    runner, store = make_runner(rules, media)
    slept: list[float] = []

    async def sleep(seconds: float) -> None:
        slept.append(seconds)

    async def done(piece: Piece) -> None:
        return None

    async def main() -> None:
        pieces = join_small_holes(make_pieces(CAMERA, at(0), at(end), [video]))
        await Scanner(runner, MarkDetector(), 30, 50, sleep=sleep).run(pieces, done)
        assert len(slept) == len(pieces)
        store.finish(at(end))

    asyncio.run(main())
    return store


def states(store: CatchupStore) -> list[tuple[datetime, str]]:
    return store._zones[ZONE]


def test_someone_walking_past_is_found_at_the_real_time(tmp_path: Path) -> None:
    video = ScriptVideo([(0, HOUR)], people=[(1801, 1809)])
    store = scan(video, [rule("gt", 0, 2)], HOUR, tmp_path)
    (found,) = store._found
    assert at(1801) <= found.row["opened_at"] <= at(1809)
    assert found.row["found_late"] is True and found.row["status"] == "resolved"
    assert found.row["condition_end_reason"] == "cleared"
    assert found.snapshot is not None and (tmp_path / found.snapshot).is_file()
    # Quiet time is only scouted: the close look covers little more than the visit and its margins.
    assert video.close_seconds < 130


def test_an_empty_post_is_found_without_any_close_look(tmp_path: Path) -> None:
    video = ScriptVideo([(0, 1200)])
    store = scan(video, [rule("lt", 1, 300)], 1200, tmp_path)
    (found,) = store._found
    # 5 minutes, after the picture was trusted (two key frames) and the count smoothed (3 s).
    assert at(300) <= found.row["opened_at"] <= at(300 + 8 + 4)
    assert found.row["condition_ended_at"] == at(1200)
    assert found.row["condition_end_reason"] == "unknown"  # nobody knows what came after the gap
    assert found.snapshot is not None and (tmp_path / found.snapshot).is_file()  # the empty post, to look at
    assert video.close_seconds == 0


def test_missing_video_is_unknown_and_never_empty(tmp_path: Path) -> None:
    # 4 minutes seen empty, 10 minutes without video, 4 minutes seen empty: the rule needs 5 in a row.
    video = ScriptVideo([(0, 240), (840, 1080)])
    store = scan(video, [rule("lt", 1, 300)], 1080, tmp_path)
    assert store._found == []
    during = [s for ts, s in states(store) if ts <= at(300)][-1]
    assert during == "unknown"
    assert (False, "system_off") in [h[1] for h in store._health]


class HoleyVideo(ScriptVideo):
    """Says it has everything, but pictures are missing in the middle, as after a disk fault."""

    def spans(self, camera_id: uuid.UUID, start: datetime, end: datetime) -> list[Span]:
        return ScriptVideo([(0, 1080)]).spans(camera_id, start, end)


def test_a_hole_inside_the_video_is_unknown_too(tmp_path: Path) -> None:
    for people in ([], [(200, 236), (850, 860)]):  # quiet around the hole, and busy around it
        video = HoleyVideo([(0, 240), (840, 1080)], people=people)
        store = scan(video, [rule("lt", 1, 300)], 1080, tmp_path)
        assert store._found == [], people
        assert [s for ts, s in states(store) if ts <= at(400)][-1] == "unknown", people


def test_a_visit_across_two_pieces_is_one_alert(tmp_path: Path) -> None:
    video = ScriptVideo([(0, 600)], people=[(290, 310)])  # a piece ends at 300
    store = scan(video, [rule("gt", 0, 5)], 600, tmp_path)
    assert len(store._found) == 1


def test_a_time_window_is_read_at_the_real_time(tmp_path: Path) -> None:
    # T0 is 20:00 UTC and the test site uses UTC.
    video = ScriptVideo([(0, 600)], people=[(100, 120)])
    outside = rule("gt", 0, 2, window={"days": [0, 1, 2, 3, 4, 5, 6], "start": "09:00", "end": "18:00"})
    inside = rule("gt", 0, 2, window={"days": [0, 1, 2, 3, 4, 5, 6], "start": "19:00", "end": "23:00"})
    assert scan(video, [outside], 600, tmp_path)._found == []
    assert len(scan(video, [inside], 600, tmp_path)._found) == 1


class OverlappingFiles(ScriptVideo):
    """One-minute files that start 2 s before the last one ended, or 3 s after, as the buffer writes them."""

    def __init__(self, shift: float) -> None:
        super().__init__([(0, 1200)])
        self._shift = shift

    def spans(self, camera_id: uuid.UUID, start: datetime, end: datetime) -> list[Span]:
        return [Span(at(i * 60 + self._shift * (i > 0)), at(i * 60 + 60)) for i in range(20)]


def test_the_timer_runs_on_where_two_files_meet(tmp_path: Path) -> None:
    for shift in (-2, 3):
        store = scan(OverlappingFiles(shift), [rule("lt", 1, 300)], 1200, tmp_path)
        assert [f.row["opened_at"] <= at(312) for f in store._found] == [True], shift
        assert [s for _, s in states(store)] == ["unknown", "empty"], shift


class StillRoom(ScriptVideo):
    """An empty, still room as the recorder gives it back (measured 26 December 2026, 14:46): key frames
    differ by only about 0.3 grey levels. At the live rate the picture jumps a little at each key frame.
    From `stuck` on the same picture comes again and again: a camera that really froze."""

    def __init__(self, end: float, stuck: float | None = None) -> None:
        super().__init__([(0, end)])
        self._stuck = stuck

    def frames(self, camera_id: uuid.UUID, span: Span, rate: float | None) -> Iterator[Frame]:
        for frame in super().frames(camera_id, span, rate):
            seconds = (frame.meta.ts - at(0)).total_seconds()
            stuck = self._stuck is not None and seconds >= self._stuck
            seed = 0 if stuck else int(seconds * 10) + 1
            image = ROOM + np.random.default_rng(seed).normal(0, 0.6, ROOM.shape)
            if rate is not None and not stuck and int(seconds) % 8 < 4:
                image += 1
            image[0, 0, 0] = 0
            yield Frame(frame.meta, image.round().astype(np.uint8))


def camera_rule() -> RuleDef:
    return rule("lt", 1, 60, measure="camera_health", zone_ids=[], camera_ids=[str(CAMERA)])


def test_a_still_room_is_not_a_stopped_camera(tmp_path: Path) -> None:
    store = scan(StillRoom(1200), [camera_rule()], 1200, tmp_path)
    assert store._found == []
    assert "frozen" not in {h[1][1] for h in store._health}
    assert [s for _, s in states(store)][-1] == "empty"


def test_a_really_frozen_camera_still_gives_one_alert(tmp_path: Path) -> None:
    store = scan(StillRoom(1200, stuck=600), [camera_rule()], 1200, tmp_path)
    (found,) = store._found
    # 30 s of the same picture to call it frozen, then the rule's 60 s.
    assert at(690) <= found.row["opened_at"] <= at(700)
    assert [s for ts, s in states(store) if ts <= at(900)][-1] == "unknown"
