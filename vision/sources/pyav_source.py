"""PyAV video source for files and RTSP. Same code path for both."""

from __future__ import annotations

import logging
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from types import TracebackType
from typing import Self

import av
import av.container
import numpy as np

from contracts.vision import FrameMeta
from vision.sources.base import Frame, SourceError, redact_url
from vision.sources.sampler import RateSampler

logger = logging.getLogger(__name__)

_MICROSECONDS = 1_000_000


class PyAVSource:
    def __init__(
        self,
        url_or_path: str,
        camera_id: str,
        rate_per_second: float,
        start_time: datetime | None = None,
        open_timeout_s: float = 10,
        read_timeout_s: float = 10,
    ) -> None:
        self._url = url_or_path
        self._safe_url = redact_url(url_or_path)
        self._camera_id = camera_id
        self._sampler = RateSampler(rate_per_second)
        self._start_time = start_time
        self._open_timeout_s = open_timeout_s
        self._read_timeout_s = read_timeout_s
        self._live = url_or_path.lower().startswith(("rtsp://", "rtsps://"))
        self._container: av.container.InputContainer | None = None
        self._frames: Iterator[av.VideoFrame] | None = None
        self._base_time = datetime.now(UTC)
        self._index = 0

    def _options(self) -> dict[str, str]:
        if not self._live:
            return {}
        # FFmpeg rtsp "timeout" is the socket I/O timeout in microseconds.
        return {
            "rtsp_transport": "tcp",
            "timeout": str(int(self._read_timeout_s * _MICROSECONDS)),
        }

    def open(self) -> None:
        if self._container is not None:
            return
        container: av.container.InputContainer | None = None
        try:
            container = av.open(self._url, mode="r", options=self._options(), timeout=self._open_timeout_s)
            stream = container.streams.video[0]
            self._frames = container.decode(stream)
        except Exception as exc:
            if container is not None:
                container.close()
            logger.warning("cannot open source %s (%s)", self._safe_url, type(exc).__name__)
            raise SourceError(f"cannot open {self._safe_url}: {type(exc).__name__}") from None
        self._container = container
        self._base_time = self._start_time or datetime.now(UTC)
        self._index = 0
        logger.info("opened source %s", self._safe_url)

    def _timestamp(self, frame: av.VideoFrame) -> datetime:
        if self._live or frame.time is None:
            return datetime.now(UTC)
        return self._base_time + timedelta(seconds=float(frame.time))

    def read(self) -> Frame | None:
        if self._frames is None:
            return None
        try:
            for av_frame in self._frames:
                ts = self._timestamp(av_frame)
                if not self._sampler.keep(ts):
                    continue
                image = np.asarray(av_frame.to_ndarray(format="rgb24"), dtype=np.uint8)
                meta = FrameMeta(
                    camera_id=self._camera_id,
                    index=self._index,
                    ts=ts,
                    width=int(image.shape[1]),
                    height=int(image.shape[0]),
                )
                self._index += 1
                return Frame(meta=meta, image=image)
        except Exception as exc:
            logger.warning("stream lost %s (%s)", self._safe_url, type(exc).__name__)
        return None

    def close(self) -> None:
        container, self._container, self._frames = self._container, None, None
        if container is not None:
            container.close()

    def __enter__(self) -> Self:
        self.open()
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        tb: TracebackType | None,
    ) -> None:
        self.close()
