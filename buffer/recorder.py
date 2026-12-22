"""Copy one go2rtc stream into one-minute files with no re-encode (stream copy)."""

from __future__ import annotations

import logging
import threading
import time
from collections.abc import Callable
from datetime import datetime
from pathlib import Path

import av
from av.error import FFmpegError

from buffer.segments import segment_path, should_cut
from contracts.buffer import BufferSettings

log = logging.getLogger(__name__)

OPTIONS = {"rtsp_transport": "tcp"}
Now = Callable[[], datetime]


def record_once(
    url: str, root: Path, camera_id: str, stop: threading.Event, now: Now, cfg: BufferSettings
) -> None:
    """Read until the stream ends or `stop` is set. Raises on a stream error."""
    src = av.open(url, options=OPTIONS, timeout=(cfg.connect_timeout_seconds, cfg.read_timeout_seconds))
    out: av.container.OutputContainer | None = None
    try:
        in_stream = src.streams.video[0]
        out_stream = None
        seg_start: float | None = None
        offset = 0
        for packet in src.demux(in_stream):
            if stop.is_set():
                break
            if packet.dts is None or packet.size == 0:
                continue
            seconds = float(packet.dts * in_stream.time_base)
            if should_cut(packet.is_keyframe, seconds, seg_start):
                if out is not None:
                    out.close()
                path = segment_path(root, camera_id, now())
                path.parent.mkdir(parents=True, exist_ok=True)
                out = av.open(str(path), "w")
                out_stream = out.add_stream_from_template(in_stream)
                seg_start, offset = seconds, packet.dts
            if out is None or out_stream is None:
                continue  # waiting for the first key frame
            packet.dts -= offset
            if packet.pts is not None:
                packet.pts -= offset
            packet.stream = out_stream
            out.mux(packet)
    finally:
        if out is not None:
            out.close()
        src.close()


def record_forever(
    url: str, root: Path, camera_id: str, stop: threading.Event, now: Now, cfg: BufferSettings
) -> None:
    """Reconnect with growing waits until `stop` is set. Never logs the address."""
    first_wait, max_wait = cfg.reconnect_first_wait_seconds, cfg.reconnect_max_wait_seconds
    wait = first_wait
    while not stop.is_set():
        started = time.monotonic()
        try:
            record_once(url, root, camera_id, stop, now, cfg)
        except (FFmpegError, OSError) as exc:
            # strerror only: the FFmpeg filename part is the stream address, never logged.
            reason = getattr(exc, "strerror", None) or ""
            log.warning("Buffer %s lost its stream (%s %s)", camera_id, type(exc).__name__, reason)
        if stop.is_set():
            return
        if time.monotonic() - started > max_wait:
            wait = first_wait  # it ran for a while, so start the waits again
        stop.wait(wait)
        wait = min(wait * 2, max_wait)
