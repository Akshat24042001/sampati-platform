"""Which time was missed, which video covers it, which parts need a close look."""

from __future__ import annotations

import uuid
from datetime import timedelta
from itertools import pairwise

from vision.catchup.plan import Look, Span, busy_spans, find_gaps, make_pieces
from vision.catchup.tests.fakes import CAMERA, ScriptVideo, at


def test_only_gaps_longer_than_the_limit_count() -> None:
    short, long = uuid.uuid4(), uuid.uuid4()
    gaps = find_gaps({short: at(80), long: at(0)}, at(100), 30)
    assert [(g.camera_id, g.start, g.end) for g in gaps] == [(long, at(0), at(100))]


def test_the_second_source_fills_only_what_the_first_lacks_and_the_rest_has_none() -> None:
    buffer, recorder = ScriptVideo([(0, 60)]), ScriptVideo([(30, 150)])
    pieces = make_pieces(CAMERA, at(0), at(200), [buffer, recorder])
    assert [(p.span, p.video) for p in pieces] == [
        (Span(at(0), at(60)), buffer),
        (Span(at(60), at(90)), recorder),
        (Span(at(90), at(150)), recorder),
        (Span(at(150), at(200)), None),
    ]


def test_pieces_cover_the_whole_gap_without_overlap() -> None:
    pieces = make_pieces(CAMERA, at(10), at(400), [ScriptVideo([(0, 100), (140, 300)])])
    assert pieces[0].span.start == at(10) and pieces[-1].span.end == at(400)
    for one, two in pairwise(pieces):
        assert one.span.end == two.span.start


def test_busy_spans_join_and_stay_inside() -> None:
    looks = [Look(at(s), None, n) for s, n in ((4, 0), (8, 1), (40, 1), (200, 1))]
    assert busy_spans(looks, 20, Span(at(0), at(210))) == [
        Span(at(0), at(60)),
        Span(at(180), at(210)),
    ]


def test_nothing_missed_makes_no_pieces() -> None:
    assert make_pieces(CAMERA, at(5), at(5) - timedelta(seconds=1), []) == []
