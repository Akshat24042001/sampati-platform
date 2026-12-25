"""The recorder as recorded video for the catch-up."""

from __future__ import annotations

import logging
import threading
import time
import uuid
from collections import deque
from collections.abc import Callable, Iterator, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Any

import av
import numpy as np
from av.error import FFmpegError

from contracts.vision import FrameMeta
from vision.catchup.plan import Span
from vision.recorder.depay import AccessUnit, is_key
from vision.recorder.isapi import RecorderApi, RecorderClock
from vision.recorder.rtsp import (
    CLOCK,
    RTP_CLOCK,
    RTP_WRAP,
    Login,
    Media,
    RecorderBusy,
    RecorderRefused,
    ReplaySession,
)
from vision.sources.base import Frame, SourceError
from vision.sources.sampler import RateSampler

log = logging.getLogger(__name__)

PIECE = timedelta(minutes=5)  # one playback at a time stays short, so a break costs little
SCOUT_MS = 4000  # the office cameras send a key frame every 4 s (docs/benchmarks/cameras-2026-12-18.md)
# (speed, seconds to wait before asking). The office recorder gives 16 times real time in all, frees it a
# moment after a playback ends, and answers 453 meanwhile. None: the ONVIF way, for recorders without Scale.
SPEEDS: tuple[tuple[int | None, float], ...] = ((16, 0), (16, 1), (16, 3), (8, 1), (4, 1))
SHORT = timedelta(seconds=1.5)  # the recorder never sends less than asked; this much less is an early stop
NO_PROGRESS = timedelta(seconds=5)  # an early stop this soon after the start is not tried again
MAX_EARLY = timedelta(seconds=10)
DECODE_THREADS = 4
KEPT = 3  # the piece being checked, the one after it, and the one being read ahead
LATE_ORDER = timedelta(seconds=1)  # pictures can be sent a little out of order
MICROSECOND = timedelta(microseconds=1)


@dataclass(frozen=True, slots=True)
class RecorderConfig:
    host: str
    login: Login = field(repr=False)
    rtsp_port: int = 554
    timeout: float = 10.0


@dataclass(frozen=True, slots=True)
class Shots:
    """What one playback sent: pictures not decoded yet, with their real time, and where it ended."""

    media: Media
    units: list[tuple[datetime, bytes]]
    end: datetime
    complete: bool
    whole: bool  # every picture, not only key frames


def split(span: Span, piece: timedelta = PIECE) -> list[Span]:
    out: list[Span] = []
    at = span.start
    while at < span.end:
        out.append(Span(at, min(at + piece, span.end)))
        at += piece
    return out


class RecorderVideo:
    """Finds each camera's channel by its address, so nobody has to type channel numbers.

    A recorder that does not answer, is busy or refuses raises SourceError, so the work waits. It never
    counts as "no video": that would close the time for good.
    """

    name = "recorder"

    def __init__(
        self,
        config: RecorderConfig,
        addresses: Mapping[uuid.UUID, str],
        api: Callable[[], RecorderApi] | None = None,
        sleep: Callable[[float], None] = time.sleep,
        numbers: Mapping[uuid.UUID, int] | None = None,
    ) -> None:
        self._config = config
        self._addresses = addresses
        self._numbers = dict(numbers or {})  # channels already known
        self._api = api or (lambda: RecorderApi(config.host, config.login, config.timeout))
        self._sleep = sleep
        self._channels: dict[str, int] | None = None
        self._clock: RecorderClock | None = None
        self.waited = 0.0
        self._lock = threading.Lock()  # one playback at a time: recorders allow only a few
        # The last stretches read, not decoded: the close look needs no second playback.
        self._kept: deque[tuple[uuid.UUID, Span, list[Shots]]] = deque(maxlen=KEPT)

    def _track(self, api: RecorderApi, camera_id: uuid.UUID) -> int | None:
        if camera_id not in self._numbers:
            if self._channels is None:
                self._channels = api.channels()
            channel = self._channels.get(self._addresses.get(camera_id, ""))
            if channel is None:
                return None
            self._numbers[camera_id] = channel
        return self._numbers[camera_id] * 100 + 1

    def spans(self, camera_id: uuid.UUID, start: datetime, end: datetime) -> list[Span]:
        api = self._api()
        try:
            track = self._track(api, camera_id)
            if track is None:
                log.warning("camera %s is not on the recorder", camera_id)
                return []
            clock = self._clock = api.clock()
            written = api.spans(track, clock.local(start), clock.local(end))
            found = [Span(clock.real(s.start), clock.real(s.end)) for s in written]
        finally:
            api.close()
        cut = [Span(max(s.start, start), min(s.end, end)) for s in found]
        return [piece for s in cut if s.start < s.end for piece in split(s)]

    def frames(self, camera_id: uuid.UUID, span: Span, rate: float | None) -> Iterator[Frame]:
        sampler = None if rate is None else RateSampler(rate)
        began = time.monotonic()
        try:
            shots = self._shots(camera_id, span, keys=rate is None)
        finally:
            self.waited += time.monotonic() - began
        index, newest = 0, span.start - MICROSECOND
        for ts, picture in _decode(shots, span, keys=rate is None):
            if ts <= newest or ts >= span.end or (sampler and not sampler.keep(ts)):
                continue
            newest = ts
            image = np.asarray(picture.to_ndarray(format="rgb24"), dtype=np.uint8)
            height, width = image.shape[:2]
            meta = FrameMeta(camera_id=str(camera_id), index=index, ts=ts, width=width, height=height)
            index += 1
            yield Frame(meta=meta, image=image)

    def _shots(self, camera_id: uuid.UUID, span: Span, *, keys: bool) -> list[Shots]:
        if (kept := self._find(camera_id, span, keys)) is not None:
            return kept
        with self._lock:
            if (kept := self._find(camera_id, span, keys)) is not None:  # read ahead in the meantime
                return kept
            shots = self._fetch(camera_id, span, SCOUT_MS if keys else None)
            if keys:
                self._kept.append((camera_id, span, shots))
            return shots

    def _find(self, camera_id: uuid.UUID, span: Span, keys: bool) -> list[Shots] | None:
        for camera, had, shots in list(self._kept):
            inside = had.start <= span.start and span.end <= had.end
            if camera == camera_id and inside and (keys or all(s.whole for s in shots)):
                return shots
        return None

    def prepare(self, camera_id: uuid.UUID, span: Span) -> None:
        try:
            self._shots(camera_id, span, keys=True)
        except SourceError as exc:  # asked again when it is needed, and reported then
            log.info("reading ahead did not work: %s", exc)

    def _fetch(self, camera_id: uuid.UUID, span: Span, intra_ms: int | None) -> list[Shots]:
        """The whole span, read before anything is decoded: a slow reader makes the recorder drop data.
        When it stops early, go on from there; when nothing more comes, the rest is a hole (Unknown)."""
        out: list[Shots] = []
        at = span.start
        while True:
            part = self._play(camera_id, Span(at, span.end), intra_ms)
            if part.units:
                out.append(part)
            if part.complete or part.end - at <= NO_PROGRESS:
                return out
            at = part.end

    def _play(self, camera_id: uuid.UUID, span: Span, intra_ms: int | None) -> Shots:
        """At a lower speed when the recorder is busy, or the ONVIF way when it knows no speeds."""
        busy: SourceError = RecorderBusy("the recorder is busy")
        speeds = list(SPEEDS)
        while speeds:
            scale, wait = speeds.pop(0)
            self._sleep(wait)
            try:
                return self._session(camera_id, span, intra_ms, scale)
            except RecorderBusy as exc:
                busy = exc
            except RecorderRefused:
                if scale is None:
                    raise
                speeds = [(None, 0)]
        raise busy

    def _session(self, camera_id: uuid.UUID, span: Span, intra_ms: int | None, scale: int | None) -> Shots:
        assert self._clock is not None  # spans() is always asked first
        cfg, clock = self._config, self._clock
        track = self._numbers[camera_id] * 100 + 1
        # The recorder counts in whole seconds: start a little early and end a little late.
        first = clock.local(span.start).replace(microsecond=0)
        last = (clock.local(span.end) + timedelta(seconds=1)).replace(microsecond=0)
        times = f"starttime={first.strftime(CLOCK)}&endtime={last.strftime(CLOCK)}"
        url = f"rtsp://{cfg.host}:{cfg.rtsp_port}/Streaming/tracks/{track}?{times}"
        with ReplaySession(cfg.host, cfg.rtsp_port, url, cfg.login, cfg.timeout) as session:
            units = list(session.play(first - clock.zone, last - clock.zone, intra_ms, scale))
        assert session.media is not None
        asked = Span(clock.real(first), clock.real(last))
        begin = session.first or 0
        whole = scale is not None or intra_ms is None
        return stamped(session.media, units, asked, begin, session.seconds, clock.ahead, whole)


def stamped(
    media: Media,
    units: Sequence[AccessUnit],
    asked: Span,
    begin: int,
    seconds: float,
    ahead: timedelta,
    whole: bool = True,
) -> Shots:
    """Each picture with its real time: the recorder's own when it sends it, else by the RTP clock.

    The office recorder starts at the key frame before the time asked for (up to 4 s early) and stops at
    the end asked for, so what it sent too much is how early it began.
    """
    early = timedelta(seconds=seconds) - (asked.end - asked.start)
    start = asked.start - early if timedelta(0) < early <= MAX_EARLY else asked.start
    out: list[tuple[datetime, bytes]] = []
    for unit in units:
        counted = start + timedelta(seconds=((unit.timestamp - begin) % RTP_WRAP) / RTP_CLOCK)
        out.append((counted if unit.taken_at is None else unit.taken_at - ahead, unit.data))
    return Shots(media, out, start + timedelta(seconds=seconds), early >= -SHORT, whole)


def _needed(part: Shots, span: Span, *, keys: bool) -> list[tuple[datetime, bytes]]:
    """From the key frame before `span` to its end; only the key frames when `keys`."""
    out: list[tuple[datetime, bytes]] = []
    for ts, data in part.units:
        if ts >= span.end + LATE_ORDER:
            break
        key = is_key(part.media.codec, data)
        if key and ts <= span.start:
            out.clear()
        if key or not keys:
            out.append((ts, data))
    return out


def _decode(shots: Sequence[Shots], span: Span, *, keys: bool) -> Iterator[tuple[datetime, av.VideoFrame]]:
    for part in shots:
        decoder = av.CodecContext.create(part.media.codec, "r")
        decoder.thread_count = DECODE_THREADS
        lead = part.media.setup
        for ts, data in _needed(part, span, keys=keys):
            packet = av.Packet(lead + data)
            lead = b""
            packet.pts = (ts - span.start) // MICROSECOND
            yield from _pictures(decoder, packet, span)
        yield from _pictures(decoder, None, span)


def _pictures(
    decoder: av.CodecContext, packet: av.Packet[Any] | None, span: Span
) -> Iterator[tuple[datetime, av.VideoFrame]]:
    try:
        pictures: Sequence[object] = decoder.decode(packet)
    except FFmpegError as exc:  # one damaged picture; the next key frame starts afresh
        log.debug("a recorded picture could not be read (%s)", type(exc).__name__)
        return
    for picture in pictures:
        if isinstance(picture, av.VideoFrame) and picture.pts is not None:
            yield span.start + picture.pts * MICROSECOND, picture
