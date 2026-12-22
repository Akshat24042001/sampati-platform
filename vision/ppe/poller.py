"""Vision side of the safety kit: refresh items and settings on the config poll, answer "Test now"."""

from __future__ import annotations

import asyncio
import logging
import time
import uuid
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime

from sqlalchemy.ext.asyncio import AsyncEngine

from vision.detect.base import Detector
from vision.ppe.hub import PpeHub
from vision.ppe.reader import PpeReader, TestRequest
from vision.ppe.trial import TrialError, grab_frame, run_trial, trial_dir

log = logging.getLogger(__name__)

NOT_FINISHED = "The test did not finish. Please try again."
NO_CAMERA = "This camera is not running in vision."
TOO_OLD = "The test waited too long. Please try again."
# A request older than this when vision sees it is refused: the screen has given up on it by then.
MAX_WAIT_SECONDS = 60.0

PersonDetectors = Callable[[uuid.UUID], Detector | None]


async def answer_test(
    reader: PpeReader, hub: PpeHub, request: TestRequest, detectors: PersonDetectors, go2rtc_host: str
) -> None:
    chosen = [i for i in hub.items if i.item_id in request.item_ids]
    age = (datetime.now(UTC) - request.created_at).total_seconds()
    log.info("safety kit test %s picked up after %.0f s", request.test_id, age)
    started = time.monotonic()
    try:
        if age > MAX_WAIT_SECONDS:
            raise TrialError(TOO_OLD)
        detector = detectors(request.camera_id)
        if detector is None:
            raise TrialError(NO_CAMERA)
        image = await asyncio.to_thread(grab_frame, go2rtc_host, request.camera_id)
        out = trial_dir() / f"{request.test_id}.jpg"
        result = await asyncio.wrap_future(hub.submit(run_trial, hub, detector, image, chosen, out))
    except TrialError as exc:
        await reader.finish_test(request.test_id, False, str(exc), None)
        log.info("safety kit test %s not done: %s", request.test_id, exc)
        return
    except Exception:
        log.exception("safety kit test %s failed", request.test_id)
        await reader.finish_test(request.test_id, False, NOT_FINISHED, None)
        return
    await reader.finish_test(request.test_id, True, None, result)
    log.info("safety kit test %s done in %.1f s", request.test_id, time.monotonic() - started)


async def poll_ppe(
    reader: PpeReader,
    hub: PpeHub,
    site_id: uuid.UUID,
    seconds: Callable[[], float],
    detectors: PersonDetectors,
    go2rtc_host: str,
) -> None:
    """Every config poll: newest items and settings, then any waiting test requests, oldest first.

    The model is loaded on the worker thread as soon as an item is switched on, so the first test
    or check does not wait for it.
    """
    warming = False
    log.info("safety kit poll started")
    while True:
        try:
            items, settings = await reader.load(site_id)
            hub.update(items, settings)
            if hub.enabled_items and not warming:
                warming = True
                hub.submit(hub.model)
            for request in await reader.pending_tests(site_id):
                await answer_test(reader, hub, request, detectors, go2rtc_host)
        except Exception:
            log.exception("safety kit poll failed")
        await asyncio.sleep(seconds())


@dataclass
class KitService:
    """The shared hub and the reader of items, settings and test requests."""

    hub: PpeHub
    reader: PpeReader

    async def poll(
        self, site_id: uuid.UUID, detectors: PersonDetectors, seconds: float, go2rtc_host: str
    ) -> None:
        await poll_ppe(self.reader, self.hub, site_id, lambda: seconds, detectors, go2rtc_host)


async def start_ppe(engine: AsyncEngine) -> KitService | None:
    """None (and logged) when the kit tables cannot be read, so vision still runs everything else."""
    reader = PpeReader(engine)
    try:
        await reader.connect()
    except Exception:
        log.exception("safety kit tables not readable, kit check off")
        return None
    return KitService(PpeHub(), reader)
