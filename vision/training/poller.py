"""Vision side of training pictures (D48): open collections to the collector, saved rows to the
database, and accuracy checks answered on the safety kit worker thread."""

from __future__ import annotations

import asyncio
import logging
import uuid
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

from sqlalchemy.ext.asyncio import AsyncEngine

from contracts.training import training_root
from vision.config import ROOT_DIR
from vision.ppe.hub import PpeHub
from vision.training.check import CheckError, run_check
from vision.training.collector import Collector
from vision.training.reader import TrainingReader

log = logging.getLogger(__name__)

NOT_FINISHED = "The check did not finish. Please try again."
NO_KIT = "The safety kit check is not running in vision."


async def answer_check(
    reader: TrainingReader, hub: PpeHub | None, site_id: uuid.UUID, check_id: uuid.UUID, root: Path
) -> None:
    try:
        if hub is None:
            raise CheckError(NO_KIT)
        samples = await reader.marked(site_id)
        result = await asyncio.wrap_future(hub.submit(run_check, hub, samples, root))
    except CheckError as exc:
        await reader.finish_check(check_id, False, str(exc), None)
        return
    except Exception:
        log.exception("training check %s failed", check_id)
        await reader.finish_check(check_id, False, NOT_FINISHED, None)
        return
    await reader.finish_check(check_id, True, None, result.model_dump())
    log.info("training check %s done on %d pictures", check_id, result.pictures)


async def poll_once(
    reader: TrainingReader, collector: Collector, hub: PpeHub | None, site_id: uuid.UUID, root: Path
) -> None:
    await reader.add_samples(site_id, collector.drain())
    collections, saved = await reader.open_collections(site_id, datetime.now(UTC))
    collector.update(collections, saved, await reader.max_people(site_id))
    for check_id in await reader.pending_checks(site_id):
        await answer_check(reader, hub, site_id, check_id, root)


@dataclass
class TrainingService:
    reader: TrainingReader
    collector: Collector
    root: Path

    async def poll(self, site_id: uuid.UUID, hub: PpeHub | None, seconds: Callable[[], float]) -> None:
        log.info("training poll started")
        while True:
            try:
                await poll_once(self.reader, self.collector, hub, site_id, self.root)
            except Exception:
                log.exception("training poll failed")
            await asyncio.sleep(seconds())


async def start_training(engine: AsyncEngine) -> TrainingService | None:
    """None (and logged) when the training tables cannot be read, so vision runs everything else."""
    reader = TrainingReader(engine)
    try:
        await reader.connect()
    except Exception:
        log.exception("training tables not readable, training pictures off")
        return None
    root = training_root(ROOT_DIR)
    return TrainingService(reader, Collector(root), root)
