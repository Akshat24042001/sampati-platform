"""Real start and length of buffer files, also of one cut off when Sampati was closed (D53)."""

from __future__ import annotations

import uuid
from datetime import datetime, timedelta
from fractions import Fraction
from pathlib import Path

import av
import numpy as np

from contracts.buffer import SEGMENT_EXTENSION, SEGMENT_NAME_FORMAT
from vision.catchup.buffer_video import BufferVideo, file_span

FPS = 5
SECONDS = 8


def _write(folder: Path, cut: bool) -> Path:
    """A file named for this minute. `cut` leaves out the closing index, as a stop in the middle does."""
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"{datetime.now().strftime(SEGMENT_NAME_FORMAT)}{SEGMENT_EXTENSION}"
    whole = folder / "whole.tmp"
    with av.open(str(whole), "w", format="matroska") as box:
        stream = box.add_stream("mpeg4", rate=FPS)
        stream.width, stream.height, stream.pix_fmt = 64, 48, "yuv420p"
        stream.codec_context.time_base = Fraction(1, FPS)
        for n in range(FPS * SECONDS):
            image = av.VideoFrame.from_ndarray(np.full((48, 64, 3), n, dtype=np.uint8), format="rgb24")
            image.pts = n
            box.mux(stream.encode(image))
        box.mux(stream.encode(None))
    data = whole.read_bytes()
    whole.unlink()
    if cut:  # an unfinished file says its length is not known
        with av.open(str(_plain(folder, data))) as box:
            assert box.duration
        at = data.index(b"\x44\x89\x88")  # Matroska Duration, 8 bytes
        data = data[:at] + b"\xec\x89" + data[at + 2 :]  # a Void element in its place
        data = data[: int(len(data) * 0.9)]
    path.write_bytes(data)
    return path


def _plain(folder: Path, data: bytes) -> Path:
    path = folder / "plain.mkv.tmp"
    path.write_bytes(data)
    return path


def test_a_cut_off_file_counts_only_what_is_in_it(tmp_path: Path) -> None:
    before = datetime.now().astimezone()
    path = _write(tmp_path / "cam", cut=True)
    with av.open(str(path)) as box:
        assert not box.duration
    span = file_span(path)
    assert span is not None
    assert timedelta(seconds=5) < span.end - span.start < timedelta(seconds=SECONDS)
    assert abs(span.start - before) < timedelta(seconds=5)


def test_a_whole_file_ends_when_it_was_written(tmp_path: Path) -> None:
    camera = uuid.uuid4()
    path = _write(tmp_path / str(camera), cut=False)
    span = file_span(path)
    assert span is not None and span.end - span.start == timedelta(seconds=SECONDS)
    video = BufferVideo(tmp_path)
    assert video.spans(camera, span.start, span.end) == [span]


def test_a_broken_file_is_no_video(tmp_path: Path) -> None:
    path = tmp_path / f"{datetime.now().strftime(SEGMENT_NAME_FORMAT)}{SEGMENT_EXTENSION}"
    path.write_bytes(b"not a video")
    assert file_span(path) is None
