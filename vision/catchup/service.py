"""Runs the catch-up jobs next to the live cameras: one camera at a time, at a limited load (D53)."""

from __future__ import annotations

import asyncio
import logging
import uuid
from collections.abc import Awaitable, Callable, Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta

from sqlalchemy.ext.asyncio import AsyncEngine

from vision.camera_runner import CameraRunner
from vision.catchup.buffer_video import BufferVideo
from vision.catchup.jobs import Job, JobStore, first_moment
from vision.catchup.plan import Piece, RecordedVideo, join_small_holes, make_pieces
from vision.catchup.scan import Scanner
from vision.catchup.store import CatchupStore
from vision.config import VisionConfig
from vision.detect.base import Detector
from vision.recorder.isapi import channel_in
from vision.recorder.rtsp import Login, RecorderRefused
from vision.recorder.video import RecorderConfig, RecorderVideo
from vision.setup_reader import Setup, SetupReader
from vision.sources.base import SourceError
from vision.zones.counter import split_ignored

log = logging.getLogger(__name__)
MAX_REFUSED = 3  # then the camera is reported as "could not be checked" and the next one goes on
WARM_UP = timedelta(minutes=2)  # watched again before carrying on, so people and counts are known at once
RETRY_SECONDS = 600.0  # the recorder may still be starting after a power cut

MakeRunner = Callable[[Setup, uuid.UUID, CatchupStore], CameraRunner | None]


def zones_of(setup: Setup, camera_id: uuid.UUID) -> list[uuid.UUID]:
    """The zones a camera writes (the lowest camera id of a zone owns it, as in the runner)."""
    counted, _ = split_ignored(setup.zones)
    return [uuid.UUID(z.zone_id) for z in counted if z.camera_ids[0] == str(camera_id)]


def owned_zones(setup: Setup) -> dict[uuid.UUID, list[uuid.UUID]]:
    """Every live camera to the zones it writes."""
    live = [cam.camera_id for cam in setup.cameras if cam.source_kind == "rtsp"]
    return {camera_id: zones_of(setup, camera_id) for camera_id in live}


def video_sources(config: VisionConfig, setup: Setup) -> list[RecordedVideo]:
    """The local buffer first, then the recorder when its login is set."""
    sources: list[RecordedVideo] = [BufferVideo(config.buffer_dir)]
    if config.recorder_host and config.recorder_user and config.recorder_password:
        login = Login(config.recorder_user, config.recorder_password)
        addresses = {c.camera_id: c.host for c in setup.cameras if c.host}
        # A camera watched through the recorder has the recorder's address; its path tells the channel.
        through = {
            c.camera_id: number
            for c in setup.cameras
            if c.host == config.recorder_host and (number := channel_in(c.stream_path or "")) is not None
        }
        recorder = RecorderConfig(config.recorder_host, login)
        sources.append(RecorderVideo(recorder, addresses, numbers=through))
    return sources


def seconds(pieces: Sequence[Piece], *, with_video: bool) -> int:
    chosen = [p.span for p in pieces if (p.video is not None) == with_video]
    return int(sum((s.end - s.start).total_seconds() for s in chosen))


@dataclass
class Catchup:
    engine: AsyncEngine
    reader: SetupReader
    site_id: uuid.UUID
    config: VisionConfig
    jobs: JobStore
    make_runner: MakeRunner
    sleep: Callable[[float], Awaitable[None]] = asyncio.sleep

    async def run(self) -> None:
        """Work through the queue, newest gap first, then stop. A failed job never stops the live cameras."""
        refused: dict[uuid.UUID, int] = {}
        while (job := await self.jobs.next_job()) is not None:
            try:
                await self._one(job)
            except RecorderRefused as exc:
                refused[job.id] = refused.get(job.id, 0) + 1
                log.warning("catch-up of camera %s: %s", job.camera_id, exc)
                if refused[job.id] >= MAX_REFUSED:
                    await self.jobs.end(job, "failed", {"reason": str(exc)})
                else:
                    await self.sleep(RETRY_SECONDS)
            except SourceError as exc:
                if "refused the login" in str(exc):  # asking again could lock the recorder account
                    log.error("catch-up stopped: %s", exc)
                    return
                log.warning("catch-up waits: %s", exc)
                await self.sleep(RETRY_SECONDS)
            except Exception:
                log.exception("catch-up of camera %s failed", job.camera_id)
                await self.jobs.end(job, "failed")

    async def _one(self, job: Job) -> None:
        setup = await self.reader.load(self.site_id)
        store = CatchupStore(self.engine, self.site_id, job.camera_id, self.config.media_dir)
        store.found = job.found
        start = job.done_to if setup is None else first_moment(job, setup.catchup.max_hours)
        zones = [] if setup is None else zones_of(setup, job.camera_id)
        store.begin(job.done_to, zones, job.resume, same=start == job.done_to)
        runner = None if setup is None else self.make_runner(setup, job.camera_id, store)
        if setup is None or runner is None:  # switched off or removed since
            store.keep_open(set(), job.done_to)
            await store.save(job.id, job.done_to, job.gap_end, resume=None)
            await self.jobs.end(job, "done", {"reason": "camera is off"})
            return
        cfg = setup.catchup
        sources = video_sources(self.config, setup)
        pieces = join_small_holes(
            await asyncio.to_thread(make_pieces, job.camera_id, start, job.gap_end, sources)
        )
        warm: list[Piece] = []
        going: set[tuple[str, str]] = set()
        if job.resume is not None and start == job.done_to:
            going = runner.carry_on(job.resume["rules"])
            again = max(job.gap_start, start - WARM_UP)
            warm = await asyncio.to_thread(make_pieces, job.camera_id, again, start, sources)
        store.keep_open(going, job.done_to)
        skipped = int((start - job.done_to).total_seconds())
        blind = job.no_video_seconds + skipped + seconds(pieces, with_video=False)
        log.info(
            "catch-up of %s: %d s with saved video, %d s without",
            runner.camera.name,
            seconds(pieces, with_video=True),
            blind,
        )
        scanner = Scanner(
            runner,
            runner.detector,
            cfg.margin_seconds,
            cfg.load_percent,
            before=lambda ts: self._permits(runner, ts),
            sleep=self.sleep,
        )
        try:
            await self._scan(job, scanner, runner, store, pieces, warm, blind)
        except SourceError:
            store.discard()
            raise
        await self.jobs.end(job, "done", {"found": store.found, "no_video_seconds": blind})
        log.info("catch-up of %s done: %d found late", runner.camera.name, store.found)

    async def _permits(self, runner: CameraRunner, ts: datetime) -> None:
        runner.set_open_permits(await self.reader.permit_zones_at(self.site_id, ts))

    async def _scan(
        self,
        job: Job,
        scanner: Scanner,
        runner: CameraRunner,
        store: CatchupStore,
        pieces: Sequence[Piece],
        warm: Sequence[Piece],
        blind: int,
    ) -> None:
        passed = blind - seconds(pieces, with_video=False)

        async def done(piece: Piece) -> None:
            nonlocal passed
            if piece.video is None:
                passed += seconds([piece], with_video=False)
            if piece.span.end < job.gap_end:
                resume = store.resume(runner.rule_state())
                await store.save(job.id, piece.span.end, job.gap_end, no_video_seconds=passed, resume=resume)

        await scanner.run([*warm, *pieces], done, warm=len(warm))
        store.finish(job.gap_end)
        await store.save(job.id, job.gap_end, job.gap_end, no_video_seconds=blind, resume=None)


async def start_catchup(
    engine: AsyncEngine,
    reader: SetupReader,
    setup: Setup,
    config: VisionConfig,
    now: datetime,
    make_runner: MakeRunner,
) -> Catchup | None:
    """Note the gaps (always: missed time must read Unknown) and return the worker when it is switched on."""
    jobs = JobStore(engine, setup.site_id)
    gaps = await jobs.note_gaps(owned_zones(setup), now, setup.catchup.min_gap_seconds)
    for gap in gaps:
        log.info("camera %s was not watched for %.0f s", gap.camera_id, (gap.end - gap.start).total_seconds())
    if not setup.catchup.enabled:
        return None
    return Catchup(engine, reader, setup.site_id, config, jobs, make_runner)


def person_detector(runners: Sequence[CameraRunner], camera_id: uuid.UUID) -> Detector | None:
    return next((r.detector for r in runners if r.camera.camera_id == camera_id), None)
