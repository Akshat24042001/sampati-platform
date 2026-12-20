"""Keeps a live camera drained: a reader thread pulls frames as fast as they arrive and keeps only the newest.

Without this, the stream is read only between checks. When checks are slow (several cameras share the
graphics card), unread video piles up and go2rtc drops the connection. With it, a slow check skips
older frames instead of falling behind, and the camera stays connected.
"""

from __future__ import annotations

import logging
import threading
from types import TracebackType
from typing import Self

from vision.sources.base import Frame, VideoSource

logger = logging.getLogger(__name__)

JOIN_SECONDS = 15.0  # longer than any read timeout, so the reader has ended before the source is closed


class LatestFrameSource:
    """Wraps a live source. `read` gives the newest frame not handed out yet, or None once it ended."""

    def __init__(self, source: VideoSource) -> None:
        self._source = source
        self._cond = threading.Condition()
        self._frame: Frame | None = None
        self._ended = False
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        self.skipped = 0

    def open(self) -> None:
        self._source.open()
        self._thread = threading.Thread(target=self._pull, name="frame-reader", daemon=True)
        self._thread.start()

    def _pull(self) -> None:
        try:
            while not self._stop.is_set():
                frame = self._source.read()
                if frame is None:
                    break
                with self._cond:
                    if self._frame is not None:
                        self.skipped += 1
                    self._frame = frame
                    self._cond.notify_all()
        finally:
            with self._cond:
                self._ended = True
                self._cond.notify_all()

    def read(self) -> Frame | None:
        with self._cond:
            self._cond.wait_for(lambda: self._frame is not None or self._ended)
            frame, self._frame = self._frame, None
            return frame

    def close(self) -> None:
        self._stop.set()
        if self._thread is not None:
            self._thread.join(JOIN_SECONDS)
            if self._thread.is_alive():
                logger.warning("frame reader did not stop in %.0f s", JOIN_SECONDS)
            self._thread = None
        if self.skipped:
            logger.info("skipped %d frames the checks could not keep up with", self.skipped)
        self._source.close()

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
