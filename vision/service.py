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
from collections.abc import Callable, Sequence
from datetime import timedelta
from pathlib import Path

from sqlalchemy.ext.asyncio import AsyncEngine, create_async_engine

from contracts.redact import install as install_redaction
from vision.camera_runner import CameraRunner
from vision.clock import SystemClock
from vision.config import ROOT_DIR, VisionConfig, load_config
from vision.detect.base import Detector
from vision.live_loop import go2rtc_url, run_live
from vision.setup_reader import Setup, SetupReader
from vision.sources.latest import LatestFrameSource
from vision.sources.pyav_source import PyAVSource
from vision.store import Store

log = logging.getLogger("vision.service")

PROVIDERS = ("CUDAExecutionProvider", "CPUExecutionProvider")
DetectorFactory = Callable[[str], Detector]


def build_detector(model: str) -> Detector:
    from vision.detect.onnx_detector import OnnxDetector

    return OnnxDetector.from_manifest(ROOT_DIR / "models" / "manifest.json", model, list(PROVIDERS))  # type: ignore[arg-type]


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


async def poll_versions(
    reader: SetupReader, site_id: uuid.UUID, runners: Sequence[CameraRunner], current: int, seconds: float
) -> None:
    """Pick up a newer published version without a restart. A failed load keeps the old rules (R26)."""
    while True:
        await asyncio.sleep(seconds)
        try:
            latest = await reader.latest_number(site_id)
            if latest is None or latest <= current:
                continue
            loaded = await reader.load_rules(site_id)
            if loaded is None:
                continue
            for runner in runners:
                runner.replace_rules(loaded[1])
            current = loaded[0]
            log.info("loaded published version %d", current)
        except Exception:
            log.exception("could not load the new version, keeping version %d", current)


def make_runners(
    setup: Setup, store: Store, media: Path, detectors: DetectorFactory, detection_dir: Path | None = None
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
            )
        )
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
        runners = make_runners(
            setup, Store(engine, site_id), config.media_dir, detectors, config.detection_dir
        )
        log.info("version %d, %d camera(s)", setup.version_number, len(runners))
        poller = asyncio.create_task(
            poll_versions(reader, site_id, runners, setup.version_number, config.poll_seconds)
        )
        try:
            files = [r for r in runners if r.camera.source_kind == "file"]
            lives = [] if once_file else [r for r in runners if r.camera.source_kind == "rtsp"]
            await asyncio.gather(*(play_file(r, loop) for r in files), *(play_live(r, config) for r in lives))
            for r in runners:
                log.info("camera %s: %d frames", r.camera.name, r.frames)
            if not once_file:
                await asyncio.Event().wait()
        finally:
            poller.cancel()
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
