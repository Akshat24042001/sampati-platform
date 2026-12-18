from __future__ import annotations

import logging
import time
from datetime import UTC, datetime, timedelta
from pathlib import Path

import av
import numpy as np
import pytest

from vision.sources.base import SourceError, redact_url
from vision.sources.fake import FakeSource, make_frame
from vision.sources.pyav_source import PyAVSource
from vision.sources.sampler import RateSampler

T0 = datetime(2026, 1, 1, tzinfo=UTC)


def _write_clip(path: Path, seconds: int = 10, fps: int = 25, w: int = 160, h: int = 90) -> None:
    with av.open(str(path), mode="w") as out:
        stream = out.add_stream("mpeg4", rate=fps)
        stream.cctx.width, stream.cctx.height, stream.cctx.pix_fmt = w, h, "yuv420p"
        for i in range(seconds * fps):
            img = np.full((h, w, 3), i % 256, dtype=np.uint8)
            frame = av.VideoFrame.from_ndarray(img, format="rgb24")
            for packet in stream.encode(frame):
                out.mux(packet)
        for packet in stream.encode():
            out.mux(packet)


def test_reads_fifty_frames_at_five_per_second(tmp_path: Path) -> None:
    clip = tmp_path / "clip.mp4"
    _write_clip(clip)
    frames = []
    with PyAVSource(str(clip), "cam1", 5, start_time=T0) as src:
        while (f := src.read()) is not None:
            frames.append(f)
    assert abs(len(frames) - 50) <= 1
    times = [f.meta.ts for f in frames]
    assert times == sorted(set(times))
    assert [f.meta.index for f in frames] == list(range(len(frames)))
    assert frames[0].meta.ts == T0
    assert frames[0].image.shape == (90, 160, 3)
    assert frames[0].image.dtype == np.uint8
    assert (frames[0].meta.width, frames[0].meta.height) == (160, 90)


def test_missing_file_raises_source_error(tmp_path: Path) -> None:
    with pytest.raises(SourceError):
        PyAVSource(str(tmp_path / "nope.mp4"), "cam1", 5).open()


@pytest.mark.parametrize("rate", [1, 5, 25])
def test_sampler_regular_rates(rate: int) -> None:
    sampler = RateSampler(rate)
    kept = sum(sampler.keep(T0 + timedelta(seconds=i * 0.04)) for i in range(250))
    assert abs(kept - 10 * rate) <= 1


def test_sampler_irregular_timestamps() -> None:
    sampler = RateSampler(2)  # interval 0.5 s
    offsets = [0.0, 0.1, 0.49, 0.5, 0.9, 1.6, 1.7, 2.1]
    kept = [o for o in offsets if sampler.keep(T0 + timedelta(seconds=o))]
    assert kept == [0.0, 0.5, 1.6, 2.1]


@pytest.mark.parametrize("rate", [0, -1, -0.5])
def test_sampler_rejects_bad_rate(rate: float) -> None:
    with pytest.raises(ValueError):
        RateSampler(rate)


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("rtsp://admin:S3cret@10.0.0.1/x", "rtsp://admin:***@10.0.0.1/x"),
        ("rtsp://admin:S3cret@10.0.0.1:554/x?a=b", "rtsp://admin:***@10.0.0.1:554/x?a=b"),
        ("rtsp://admin:p%40ss%3Aw@10.0.0.1/x", "rtsp://admin:***@10.0.0.1/x"),
        ("rtsp://admin:p@ss@10.0.0.1/x", "rtsp://admin:***@10.0.0.1/x"),
        ("rtsp://admin@10.0.0.1/x", "rtsp://admin@10.0.0.1/x"),
        ("rtsp://10.0.0.1:554/x", "rtsp://10.0.0.1:554/x"),
        ("C:/clips/a.mp4", "C:/clips/a.mp4"),
    ],
)
def test_redact_url(raw: str, expected: str) -> None:
    assert redact_url(raw) == expected


def test_redaction_in_error_path(caplog: pytest.LogCaptureFixture, tmp_path: Path) -> None:
    caplog.set_level(logging.DEBUG)
    url = "rtsp://admin:S3cret@10.255.255.1:554/x"
    started = time.monotonic()
    with pytest.raises(SourceError) as info:
        PyAVSource(url, "cam1", 5, open_timeout_s=2, read_timeout_s=2).open()
    assert time.monotonic() - started < 10
    assert "S3cret" not in str(info.value)
    assert info.value.__cause__ is None
    assert "S3cret" not in caplog.text
    assert all("S3cret" not in r.getMessage() for r in caplog.records)


def test_fake_source_plays_frames_once() -> None:
    frames = [make_frame("c", i, T0 + timedelta(seconds=i)) for i in range(3)]
    with FakeSource(frames) as src:
        got = [src.read() for _ in range(4)]
    assert got[:3] == frames
    assert got[3] is None
