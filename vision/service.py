"""Vision service: runs every camera of the site and writes to the database (D26).

    python -m vision.service [--once-file] [--loop]

File cameras play their clip once on the clip's own timeline (the camera's creation time is time
zero, so a second run repeats the same times and cannot double an incident). `--loop` plays it
again and again. `--once-file` exits when every clip has finished; without it the service keeps
watching for a newer published version until stopped. `rtsp` cameras are read from the go2rtc
restream (SAMPATI_VISION_GO2RTC_HOST and _RTSP_PORT, no login in the address) and reconnect on their
own; `--once-file` leaves them out. Logging only; camera addresses are never logged.
"""

from __future__ import annotations

import argparse
import asyncio
import logging
import sys
import uuid
from collections.abc import Awaitable, Callable, Coroutine, Sequence
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

from sqlalchemy.ext.asyncio import AsyncEngine, create_async_engine

from contracts.redact import install as install_redaction
from vision.camera_runner import CameraRunner
from vision.catchup.service import person_detector, start_catchup
from vision.catchup.store import CatchupStore
from vision.clock import SystemClock
from vision.config import ROOT_DIR, VisionConfig, load_config
from vision.detect.base import Detector
from vision.detect.person_filter import LOWEST_CONFIDENCE, LOWEST_HEIGHT
from vision.live_loop import go2rtc_url, run_live
from vision.ppe.hub import PpeHub
from vision.ppe.poller import start_ppe
from vision.rules.engine import validate_rule
from vision.setup_reader import Setup, SetupReader
from vision.sources.latest import LatestFrameSource
from vision.sources.pyav_source import PyAVSource
from vision.store import Store
from vision.training.collector import Collector
from vision.training.poller import start_training

log = logging.getLogger("vision.service")

PROVIDERS = ("CUDAExecutionProvider", "CPUExecutionProvider")
DetectorFactory = Callable[[str], Detector]


def build_detector(model: str) -> Detector:
    from vision.detect.onnx_detector import OnnxDetector

    return OnnxDetector.from_manifest(
        ROOT_DIR / "models" / "manifest.json",
        model,  # type: ignore[arg-type]
        list(PROVIDERS),
        min_confidence=LOWEST_CONFIDENCE,  # each camera then applies its own limits
        min_height_fraction=LOWEST_HEIGHT,
    )


async def play_file(runner: CameraRunner, loop: bool) -> None:
    """Play the camera's clip once, or again and again with `loop`, continuing the clip timeline."""
    cam = runner.camera
    path = ROOT_DIR / (cam.file_path or "")
    start = cam.created_at
    while True:
        source = PyAVSource(str(path), str(cam.camera_id), cam.checks_per_second, start_time=start)
        await runner.run(source)
        if not loop or runner.last_ts is None:
            return
        start = runner.last_ts + timedelta(seconds=1)


async def play_live(runner: CameraRunner, config: VisionConfig) -> None:
    """Read a camera from the go2rtc restream (no login, D30) until stopped, reconnecting as needed."""
    cam = runner.camera
    url = go2rtc_url(config.go2rtc_host, config.go2rtc_rtsp_port, str(cam.camera_id))

    def factory() -> LatestFrameSource:
        # Drained by its own thread so slow checks skip frames instead of losing the connection.
        return LatestFrameSource(
            PyAVSource(
                url,
                str(cam.camera_id),
                cam.checks_per_second,
                open_timeout_s=cam.connect_timeout_seconds,
                read_timeout_s=cam.read_timeout_seconds,
            )
        )

    await run_live(runner, factory, SystemClock())


def apply_setup(setup: Setup, runners: Sequence[CameraRunner]) -> None:
    """Swap every camera to the new zones and rules. Rules are checked for all first, so one bad
    rule changes nothing anywhere."""
    for rule in setup.rules:
        validate_rule(rule)
    for runner in runners:
        cam_id = str(runner.camera.camera_id)
        zones = [z for z in setup.zones if cam_id in z.camera_ids]
        runner.replace_setup(zones, setup.zone_smoothing, setup.rules, setup.zone_hold)
        runner.set_timezone(setup.timezone)
        cam = next((c for c in setup.cameras if c.camera_id == runner.camera.camera_id), None)
        if cam is not None:
            runner.replace_still(cam.still)
            runner.replace_strip(cam.strip)
            runner.replace_people(cam.people)
            runner.replace_blocked(cam.blocked)
            runner.replace_track(cam.track)
            runner.replace_head_blur(cam.head_blur)


class Fleet:
    """The live cameras running now. Starts a camera's loop when it is switched on and stops it when
    it is switched off, without a restart. File cameras are not touched."""

    def __init__(
        self,
        runners: list[CameraRunner],
        make: Callable[[Setup], list[CameraRunner]],
        play: Callable[[CameraRunner], Coroutine[Any, Any, None]],
    ) -> None:
        self.runners = runners
        self._make = make
        self._play = play
        self._tasks: dict[uuid.UUID, asyncio.Task[None]] = {}

    def start(self, runner: CameraRunner) -> None:
        task = asyncio.create_task(self._play(runner))
        task.add_done_callback(self._ended)
        self._tasks[runner.camera.camera_id] = task

    @staticmethod
    def _ended(task: asyncio.Task[None]) -> None:
        if not task.cancelled() and task.exception() is not None:
            log.error("a camera loop stopped", exc_info=task.exception())

    def sync(self, setup: Setup) -> None:
        """Start the live cameras of `setup` that are not running and stop the ones that are not in it."""
        wanted = {c.camera_id for c in setup.cameras if c.source_kind == "rtsp"}
        for cam_id in set(self._tasks) - wanted:
            self._tasks.pop(cam_id).cancel()
            self.runners[:] = [r for r in self.runners if r.camera.camera_id != cam_id]
            log.info("camera %s switched off, stopped", cam_id)
        fresh = [c for c in setup.cameras if c.source_kind == "rtsp" and c.camera_id not in self._tasks]
        for runner in self._make(replace(setup, cameras=fresh)):
            self.runners.append(runner)
            self.start(runner)
            log.info("camera %s switched on, started", runner.camera.name)

    def stop(self) -> None:
        for task in self._tasks.values():
            task.cancel()


async def refresh_permits(reader: SetupReader, site_id: uuid.UUID, runners: Sequence[CameraRunner]) -> None:
    """Hand every camera the zones with an open permit to work (D43). No version reload needed."""
    zones = await reader.open_permit_zones(site_id, datetime.now(UTC))
    for runner in runners:
        runner.set_open_permits(zones)


async def poll_versions(
    reader: SetupReader,
    site_id: uuid.UUID,
    runners: Sequence[CameraRunner],
    current: Setup,
    fleet: Fleet | None = None,
    on_loaded: Callable[[int], Awaitable[None]] | None = None,
) -> None:
    """Pick up a newer published version, a camera switched on or off, or a changed setting, without a
    restart (blueprint 4.4).

    Waits `vision.config_poll_seconds` between looks. A version that fails to load keeps the old
    zones and rules running, is logged, and is not tried again until something newer changes.
    """
    number, seconds, failed = current.version_number, current.poll_seconds, None
    known = frozenset(c.camera_id for c in current.cameras)
    stamp: tuple[int, str] | None = None
    while True:
        await asyncio.sleep(seconds)
        latest: int | None = None
        enabled = known
        try:
            await refresh_permits(reader, site_id, runners)
            latest = await reader.latest_number(site_id)
            if fleet is not None:
                enabled = await reader.enabled_camera_ids(site_id)
            now_stamp = await reader.settings_stamp(site_id)
            settings_changed = stamp is not None and now_stamp != stamp
            stamp = now_stamp
            unchanged = latest is not None and latest <= number and enabled == known and not settings_changed
            if latest is None or unchanged or (latest, enabled) == failed:
                continue
            setup = await reader.load(site_id)
            if setup is None:
                continue
            apply_setup(setup, runners)
            if fleet is not None:
                fleet.sync(setup)
            known = enabled
            number, seconds = setup.version_number, setup.poll_seconds
            log.info("loaded published version %d", number)
            if on_loaded is not None:
                await on_loaded(number)
        except Exception:
            failed = (latest, enabled)
            log.exception("could not load version %s, keeping version %d", latest, number)


def make_runners(
    setup: Setup,
    store: Store | CatchupStore,
    media: Path,
    detectors: DetectorFactory,
    detection_dir: Path | None = None,
    ppe: PpeHub | None = None,
    collector: Collector | None = None,
) -> list[CameraRunner]:
    cache: dict[str, Detector] = {}
    runners: list[CameraRunner] = []
    for cam in setup.cameras:
        usable = cam.source_kind == "rtsp" or (cam.source_kind == "file" and cam.file_path)
        if not usable:
            log.warning("camera %s has no usable source, skipped", cam.name)
            continue
        zones = [z for z in setup.zones if str(cam.camera_id) in z.camera_ids]
        if cam.model not in cache:
            cache[cam.model] = detectors(cam.model)
        runners.append(
            CameraRunner(
                cam,
                setup.site_id,
                zones,
                setup.zone_smoothing,
                setup.rules,
                store,
                media,
                cache[cam.model],
                detection_dir,
                ppe,
                setup.zone_hold,
                setup.timezone,
            )
        )
        runners[-1].collector = collector
    return runners


async def run_service(
    config: VisionConfig,
    *,
    once_file: bool,
    loop: bool = False,
    detectors: DetectorFactory = build_detector,
    engine: AsyncEngine | None = None,
) -> int:
    own = engine is None
    engine = engine or create_async_engine(config.database_url())
    try:
        reader = SetupReader(engine)
        await reader.connect()
        site_id = await reader.first_site_id()
        setup = None if site_id is None else await reader.load(site_id)
        if site_id is None or setup is None:
            log.error("no site or no published version yet, nothing to run")
            return 1
        store = Store(engine, site_id)
        ppe = await start_ppe(engine)
        training = await start_training(engine)
        collector = training.collector if training else None
        runners = make_runners(
            setup,
            store,
            config.media_dir,
            detectors,
            config.detection_dir,
            ppe.hub if ppe else None,
            collector,
        )
        log.info("version %d, %d camera(s)", setup.version_number, len(runners))
        await refresh_permits(reader, site_id, runners)

        async def report(number: int) -> None:
            try:
                await store.loaded_version(number)
            except Exception:
                log.exception("could not report the loaded version")

        await report(setup.version_number)

        def late_runner(fresh: Setup, camera_id: uuid.UUID, late: CatchupStore) -> CameraRunner | None:
            """A runner for the past: same zones, rules and person model as live, its own store."""
            cams = [c for c in fresh.cameras if c.camera_id == camera_id]
            detector = person_detector(fleet.runners, camera_id)
            if not cams or detector is None:
                return None
            made = make_runners(replace(fresh, cameras=cams), late, config.media_dir, lambda _: detector)
            return made[0] if made else None

        # Before any live frame: the first one moves the watermark that marks where the gap began (D53).
        catchup = None
        if not once_file:
            catchup = await start_catchup(engine, reader, setup, config, datetime.now(UTC), late_runner)
        catchup_task = None
        fleet = Fleet(
            runners,
            lambda s: make_runners(
                s,
                store,
                config.media_dir,
                detectors,
                config.detection_dir,
                ppe.hub if ppe else None,
                collector,
            ),
            lambda r: play_live(r, config),
        )
        poller = asyncio.create_task(poll_versions(reader, site_id, runners, setup, fleet, report))
        kit_poller = None
        if ppe is not None:

            def detector_of(camera_id: uuid.UUID) -> Detector | None:
                return person_detector(fleet.runners, camera_id)

            kit = ppe.poll(site_id, detector_of, setup.poll_seconds, config.go2rtc_host)
            kit_poller = asyncio.create_task(kit)
        training_poller = None
        if training is not None:
            seconds = setup.poll_seconds
            training_poller = asyncio.create_task(
                training.poll(site_id, ppe.hub if ppe else None, lambda: seconds)
            )
        try:
            files = [r for r in runners if r.camera.source_kind == "file"]
            if not once_file:
                for r in runners:
                    if r.camera.source_kind == "rtsp":
                        fleet.start(r)
                if catchup is not None:
                    catchup_task = asyncio.create_task(catchup.run())
                    catchup_task.add_done_callback(fleet._ended)
            await asyncio.gather(*(play_file(r, loop) for r in files))
            for r in runners:
                log.info("camera %s: %d frames", r.camera.name, r.frames)
            if not once_file:
                await asyncio.Event().wait()
        finally:
            poller.cancel()
            if catchup_task is not None:
                catchup_task.cancel()
            if kit_poller is not None:
                kit_poller.cancel()
            if training_poller is not None:
                training_poller.cancel()
            if training is not None:
                training.collector.close()
            if ppe is not None:
                ppe.hub.close()
            fleet.stop()
        return 0
    finally:
        if own:
            await engine.dispose()


def configure_logging() -> None:
    logging.basicConfig(
        level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s", stream=sys.stdout
    )
    install_redaction()


def main(argv: Sequence[str] | None = None) -> int:
    configure_logging()
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--once-file", action="store_true", help="exit when every file camera has finished")
    p.add_argument("--loop", action="store_true", help="play file cameras again and again")
    args = p.parse_args(argv)
    if args.loop and args.once_file:
        p.error("--loop and --once-file cannot be used together")
    try:
        return asyncio.run(run_service(load_config(), once_file=args.once_file, loop=args.loop))
    except KeyboardInterrupt:
        log.info("stopped")
        return 0


if __name__ == "__main__":
    sys.exit(main())
