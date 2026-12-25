"""The local buffer as recorded video. Files are one minute long; names hold local time to the minute.

The exact start comes from the file's last write time minus its length, or for a cut-off file from when it
was made, kept inside the named minute.
"""

from __future__ import annotations

import logging
import uuid
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from pathlib import Path

import av
import numpy as np
from av.error import FFmpegError

from contracts.buffer import SEGMENT_EXTENSION, SEGMENT_NAME_FORMAT
from contracts.vision import FrameMeta
from vision.catchup.plan import Span
from vision.sources.base import Frame
from vision.sources.sampler import RateSampler

log = logging.getLogger(__name__)
MINUTE = timedelta(minutes=1)
DECODE_THREADS = 2  # leaves the other cores to the live cameras


def named_minute(path: Path) -> datetime | None:
    try:
        return datetime.strptime(path.stem, SEGMENT_NAME_FORMAT).astimezone(UTC)
    except ValueError:
        return None


def _length(box: av.container.InputContainer) -> timedelta:
    """From the first picture to the last one. A longer guess would hide the recorder's video behind it."""
    stream = box.streams.video[0]
    last = timedelta(0)
    try:
        for packet in box.demux(stream):
            if packet.pts is not None and packet.time_base is not None:
                last = max(last, timedelta(seconds=float(packet.pts * packet.time_base)))
    except FFmpegError:  # the last picture is often half written
        pass
    return last


def file_span(path: Path) -> Span | None:
    """Real start and end of one file, or None when it cannot be read."""
    minute = named_minute(path)
    if minute is None:
        return None
    try:
        with av.open(str(path)) as box:
            length = timedelta(microseconds=box.duration or 0)
            whole = length > timedelta(0)
            if not whole:  # cut off by a crash or a stop: count what is really in it
                length = _length(box)
        kept = path.stat()
    except (FFmpegError, OSError):
        return None
    if length <= timedelta(0):
        return None
    # Windows does not keep the last write time of a cut-off file, but it knows when the file was made.
    began = kept.st_mtime - length.total_seconds() if whole else getattr(kept, "st_birthtime", kept.st_mtime)
    start = min(max(datetime.fromtimestamp(began, UTC), minute), minute + MINUTE)
    return Span(start, start + length)


class BufferVideo:
    name = "buffer"
    waited = 0.0  # a local file is there at once

    def __init__(self, root: Path) -> None:
        self._root = root
        self._files: dict[tuple[uuid.UUID, datetime], Path] = {}

    def spans(self, camera_id: uuid.UUID, start: datetime, end: datetime) -> list[Span]:
        out: list[Span] = []
        for path in sorted((self._root / str(camera_id)).glob(f"*{SEGMENT_EXTENSION}")):
            minute = named_minute(path)
            if minute is None or minute >= end or minute + 3 * MINUTE <= start:
                continue
            span = file_span(path)
            if span is None or span.end <= start or span.start >= end:
                continue
            self._files[(camera_id, span.start)] = path
            out.append(span)
        return sorted(out, key=lambda s: s.start)

    def _file(self, camera_id: uuid.UUID, span: Span) -> tuple[datetime, Path] | None:
        """The file holding this span: the newest one that starts at or before it."""
        mine = [(s, p) for (cam, s), p in self._files.items() if cam == camera_id and s <= span.start]
        return max(mine) if mine else None

    def prepare(self, camera_id: uuid.UUID, span: Span) -> None:
        """Nothing to do: the files are on this PC."""

    def frames(self, camera_id: uuid.UUID, span: Span, rate: float | None) -> Iterator[Frame]:
        found = self._file(camera_id, span)
        if found is None:
            return
        began, path = found
        sampler = None if rate is None else RateSampler(rate)
        index = 0
        try:
            with av.open(str(path)) as box:
                stream = box.streams.video[0]
                stream.codec_context.thread_count = DECODE_THREADS
                if rate is None:
                    stream.codec_context.skip_frame = "NONKEY"
                for picture in box.decode(stream):
                    ts = began + timedelta(seconds=float(picture.time or 0.0))
                    if ts >= span.end:
                        return
                    if ts < span.start or (sampler is not None and not sampler.keep(ts)):
                        continue
                    image = np.asarray(picture.to_ndarray(format="rgb24"), dtype=np.uint8)
                    meta = FrameMeta(
                        camera_id=str(camera_id),
                        index=index,
                        ts=ts,
                        width=int(image.shape[1]),
                        height=int(image.shape[0]),
                    )
                    index += 1
                    yield Frame(meta=meta, image=image)
        except (FFmpegError, OSError) as exc:
            log.warning("saved video %s stopped early (%s)", path.name, type(exc).__name__)
