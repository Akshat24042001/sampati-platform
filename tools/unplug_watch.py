"""Watch one camera during the Phase 3 unplug test (P3-07) and report the times. Read only.

Polls the database every half second: the camera's last frame time (watermark), its health, its zones'
state and new incidents. Prints each change and, at the end, how long the zones took to show Can't see
after the last frame, and whether any Empty period or incident appeared during the outage.
Usage: .venv/Scripts/python -m tools.unplug_watch --camera "Office floor" --minutes 5
"""

from __future__ import annotations

import argparse
import asyncio
import logging
import sys
from datetime import UTC, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncConnection

from backend.app.core.config import get_settings
from backend.app.core.database import make_engine
from backend.app.modules.cameras.models import Camera
from contracts.db.tables import camera_health_periods, incidents, vision_watermarks, zone_state_periods

logger = logging.getLogger("unplug_watch")
POLL_SECONDS = 0.5
TARGET_SECONDS = 15.0


async def _snapshot(
    conn: AsyncConnection, camera_id: object
) -> tuple[datetime | None, bool | None, str | None]:
    last = await conn.scalar(
        select(vision_watermarks.c.last_ts).where(vision_watermarks.c.camera_id == camera_id)
    )
    health = await conn.scalar(
        select(camera_health_periods.c.healthy)
        .where(camera_health_periods.c.camera_id == camera_id)
        .order_by(camera_health_periods.c.started_at.desc())
        .limit(1)
    )
    state = await conn.scalar(
        select(zone_state_periods.c.state).order_by(zone_state_periods.c.started_at.desc()).limit(1)
    )
    return last, health, state


async def watch(camera_name: str, minutes: float) -> int:
    engine = make_engine(get_settings().database_url())
    started = datetime.now(UTC)
    end = started + timedelta(minutes=minutes)
    last_frame_before_gap: datetime | None = None
    unknown_at: datetime | None = None
    empty_during_gap = False
    prev: tuple[object, object, object] | None = None
    async with engine.connect() as conn:
        camera_id = await conn.scalar(select(Camera.id).where(Camera.name == camera_name))
        if camera_id is None:
            logger.error("No camera named %s", camera_name)
            return 1
        while datetime.now(UTC) < end:
            now = datetime.now(UTC)
            last, healthy, state = await _snapshot(conn, camera_id)
            await conn.rollback()  # fresh read each poll
            frame_age = (now - last).total_seconds() if last else None
            gap = frame_age is not None and frame_age > 2.0
            if gap and last_frame_before_gap is None:
                last_frame_before_gap = last
            if not gap and last_frame_before_gap is not None and unknown_at is not None:
                logger.info("%s frames back", now.strftime("%H:%M:%S"))
            if gap and state == "unknown" and unknown_at is None:
                unknown_at = now
            if gap and state == "empty":
                empty_during_gap = True
            current = (healthy, state, gap)
            if current != prev:
                age = f"{frame_age:.1f}" if frame_age is not None else "none"
                logger.info(
                    "%s healthy=%s zone=%s last frame %s s ago", now.strftime("%H:%M:%S"), healthy, state, age
                )
                prev = current
            await asyncio.sleep(POLL_SECONDS)
        since = last_frame_before_gap or started  # only incidents from the outage on count
        new_incidents = await conn.scalar(
            select(incidents.c.id).where(incidents.c.opened_at >= since).limit(1)
        )
    await engine.dispose()
    if last_frame_before_gap is None or unknown_at is None:
        logger.info("No outage seen in %s minutes.", minutes)
        return 1
    took = (unknown_at - last_frame_before_gap).total_seconds()
    logger.info(
        "Last frame %s, Can't see %s: %.1f s (target under %.0f s)",
        last_frame_before_gap.strftime("%H:%M:%S"),
        unknown_at.strftime("%H:%M:%S"),
        took,
        TARGET_SECONDS,
    )
    logger.info(
        "Empty during the outage: %s. New incident since the outage began: %s.",
        "YES" if empty_during_gap else "no",
        "YES" if new_incidents else "no",
    )
    return 0 if took < TARGET_SECONDS and not empty_during_gap and not new_incidents else 1


def main() -> int:
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    parser = argparse.ArgumentParser(description="Watch a camera during the unplug test.")
    parser.add_argument("--camera", default="Office floor")
    parser.add_argument("--minutes", type=float, default=5.0)
    args = parser.parse_args()
    return asyncio.run(watch(args.camera, args.minutes))


if __name__ == "__main__":
    sys.exit(main())
