"""Two passes over saved video (D53): scout the key frames, then look closely where someone is seen.

The close look is the live runner at the live check rate, so it finds what live would have found. The
live tracker must see a person twice in a row, so running it on key frames alone would lose people who
walk past; the scout therefore only asks "is anyone there?" and never decides a rule by itself.
A still, empty room also looks frozen on key frames alone, so that too is left to the close look (D65).
Between two empty key frames the area is taken as empty. Without video everything is Unknown.
"""

from __future__ import annotations

import asyncio
import logging
import time
from collections.abc import Awaitable, Callable, Iterator, Sequence
from datetime import datetime, timedelta

from contracts.vision import HealthReason
from vision.camera_runner import CameraRunner
from vision.catchup.plan import MAX_QUIET_BRIDGE, Look, Piece, Span, busy_spans
from vision.detect.base import Detector
from vision.health.checker import HealthChecker
from vision.sources.base import Frame, SourceError

log = logging.getLogger(__name__)
QUIET_STEP = timedelta(seconds=1)
# Measured on 25 clips of the office cameras (D53): at this score every clip with a person was flagged.
SCOUT_SCORE = 0.5


class Scout:
    """Looks at the key frames of a piece. Keeps its own picture health across pieces."""

    def __init__(self, runner: CameraRunner, detector: Detector) -> None:
        self._cam = runner.camera
        self._detector = detector
        self._runner = runner
        self._health = HealthChecker(str(runner.camera.camera_id), runner.camera.health)

    def look(self, piece: Piece) -> list[Look]:
        if piece.video is None:
            return []
        out: list[Look] = []
        for frame in piece.video.frames(self._cam.camera_id, piece.span, None):
            health = self._health.observe(frame)
            people = self._around(frame) if health.healthy else 0
            out.append(Look(frame.meta.ts, health.reason, people))
        return out

    def _around(self, frame: Frame) -> int:
        """Things worth a close look: people, plus vehicles and animals when a rule needs them."""
        if self._runner.wants_things():
            seen, things = self._detector.detect_things(frame.image)
            scores = [d.confidence for d in seen] + [t.confidence for t in things]
        else:
            scores = [d.confidence for d in self._detector.detect(frame.image)]
        return sum(1 for score in scores if score >= SCOUT_SCORE)


def quiet_times(
    looks: Sequence[Look], busy: Sequence[Span], within: Span, before: Look | None = None
) -> Iterator[tuple[datetime, Look]]:
    """Every second outside the busy parts that lies between two close looks, with the look it follows.

    After a look with no other close behind it the video has a hole: one Unknown moment is given.
    `before` is the last look of the piece before, so time does not break where two files meet.
    """
    if before is not None and looks[0].ts - before.ts <= MAX_QUIET_BRIDGE:
        ts = within.start
        while ts < looks[0].ts:
            if not any(b.start <= ts < b.end for b in busy):
                yield ts, before
            ts += QUIET_STEP
    for at, look in enumerate(looks):
        after = looks[at + 1].ts if at + 1 < len(looks) else within.end
        hole = after - look.ts > MAX_QUIET_BRIDGE
        until = look.ts + QUIET_STEP if hole else after
        ts = look.ts
        while ts < until:
            if not any(b.start <= ts < b.end for b in busy):
                yield ts, look
            ts += QUIET_STEP
        if hole and not any(b.start <= ts < b.end for b in busy):
            yield ts, Look(ts, HealthReason.SYSTEM_OFF, 0)


class Scanner:
    """Runs one camera through its pieces in time order."""

    def __init__(
        self,
        runner: CameraRunner,
        detector: Detector,
        margin_seconds: float,
        load_percent: float,
        before: Callable[[datetime], Awaitable[None]] | None = None,
        sleep: Callable[[float], Awaitable[None]] = asyncio.sleep,
    ) -> None:
        self._runner = runner
        self._scout = Scout(runner, detector)
        self._margin = margin_seconds
        self._rest = 100.0 / max(1.0, min(100.0, load_percent)) - 1.0
        self._before = before
        self._sleep = sleep
        self.close_seconds = 0.0
        self._now: Piece | None = None
        self._ahead: asyncio.Task[None] | None = None
        runner.still = self._still

    def _still(self, ts: datetime) -> Frame | None:
        """The key frame nearest to ts, for an alert that opens while nobody is in view."""
        if self._now is None or self._now.video is None:
            return None
        within = self._now.span
        span = Span(max(within.start, ts - MAX_QUIET_BRIDGE), min(within.end, ts + MAX_QUIET_BRIDGE))
        nearest: Frame | None = None
        try:
            for frame in self._now.video.frames(self._runner.camera.camera_id, span, None):
                if nearest is None or abs(frame.meta.ts - ts) < abs(nearest.meta.ts - ts):
                    nearest = frame
        except SourceError as exc:  # the alert matters more than its picture
            log.warning("no picture for a late alert: %s", exc)
        return nearest

    async def run(
        self, pieces: Sequence[Piece], done: Callable[[Piece], Awaitable[None]], warm: int = 0
    ) -> None:
        """`done(piece)` is awaited after each piece, when every result up to its end is known.

        The first `warm` pieces were checked before: they only fill the counts, and nothing is kept.
        """
        try:
            await self._run(pieces, done, warm)
        finally:
            if self._ahead is not None:  # never leave a playback open behind
                await asyncio.wait([self._ahead])

    def _read_ahead(self, pieces: Sequence[Piece], at: int) -> None:
        """Start getting the piece at `at` while the one before is checked."""
        if at < len(pieces) and (video := pieces[at].video) is not None:
            camera, span = self._runner.camera.camera_id, pieces[at].span
            self._ahead = asyncio.create_task(asyncio.to_thread(video.prepare, camera, span))

    async def _run(
        self, pieces: Sequence[Piece], done: Callable[[Piece], Awaitable[None]], warm: int
    ) -> None:
        looks: list[list[Look]] = []
        for at, piece in enumerate(pieces):
            began, waited, closed = time.monotonic(), self._waited(pieces), self.close_seconds
            while len(looks) < min(at + 2, len(pieces)):  # one piece ahead, for the margin at the edge
                looks.append(await asyncio.to_thread(self._scout.look, pieces[len(looks)]))
            self._read_ahead(pieces, len(looks))
            if self._before is not None:
                await self._before(piece.span.start)
            near = [x for group in looks[max(0, at - 1) : at + 2] for x in group]
            before = looks[at - 1][-1] if at > 0 and looks[at - 1] else None
            self._now = piece
            self._runner.warming = at < warm
            await self._piece(piece, looks[at], near, before)
            if at >= warm:
                await done(piece)
            idle = self._waited(pieces) - waited  # waiting for the recorder is a rest already
            took = time.monotonic() - began
            rest = max(0.0, (took - idle) * self._rest - idle)
            log.info(
                "checked %s to %s in %.0f s (recorder %.0f s, close look at %.0f s of video), rest %.0f s",
                piece.span.start.isoformat(timespec="seconds"),
                piece.span.end.isoformat(timespec="seconds"),
                took,
                idle,
                self.close_seconds - closed,
                rest,
            )
            await self._sleep(rest)

    @staticmethod
    def _waited(pieces: Sequence[Piece]) -> float:
        return sum(v.waited for v in {id(p.video): p.video for p in pieces}.values() if v is not None)

    async def _piece(self, piece: Piece, looks: list[Look], near: list[Look], before: Look | None) -> None:
        if piece.video is None or not looks:
            await self._runner.blind(piece.span.start)
            return
        busy = busy_spans(near, self._margin, piece.span, self._runner.camera.health.frozen_seconds)
        parts: list[tuple[datetime, Span | Look]] = [(b.start, b) for b in busy]
        parts += list(quiet_times(looks, busy, piece.span, before))
        for ts, part in sorted(parts, key=lambda p: p[0]):
            if isinstance(part, Span):
                await self._close(piece, part)
            else:
                await self._runner.quiet(ts, part.reason)

    async def _close(self, piece: Piece, span: Span) -> None:
        assert piece.video is not None
        cam = self._runner.camera
        frames = piece.video.frames(cam.camera_id, span, cam.checks_per_second)
        self.close_seconds += (span.end - span.start).total_seconds()

        def next_frame() -> Frame | None:
            return next(frames, None)

        last = span.start
        while (frame := await asyncio.to_thread(next_frame)) is not None:
            if frame.meta.ts - last > MAX_QUIET_BRIDGE:
                await self._runner.blind(last + QUIET_STEP)
            await self._runner.process(frame)
            last = frame.meta.ts
        if span.end - last > MAX_QUIET_BRIDGE:
            await self._runner.blind(last + QUIET_STEP)
