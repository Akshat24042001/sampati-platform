"""Zone states for the Today screen (blueprint 3.3, SPEC A4).

A zone is Unknown, never Empty, when no state was recorded, or when no camera covering it is known to
be healthy. One healthy camera is enough to trust the recorded state.
"""

from __future__ import annotations

import uuid
from datetime import datetime, time

from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.core.security import utcnow
from backend.app.modules.rules import service as versions
from backend.app.modules.settings import service as settings_service
from backend.app.modules.today import repository
from backend.app.modules.today.schemas import StateName, StatePeriodOut, ZoneStateOut, ZoneStatesOut
from backend.app.modules.zones import service as zones

UNKNOWN: StateName = "unknown"


def day_start(now: datetime) -> datetime:
    """Midnight of the current day, in the same zone as `now`."""
    return datetime.combine(now.date(), time.min, tzinfo=now.tzinfo)


async def zone_states(session: AsyncSession, *, now: datetime | None = None) -> ZoneStatesOut:
    site_id = await settings_service.require_site(session)
    now = now or utcnow()
    start = day_start(now)
    version = await versions.latest_published(session, site_id)
    if version is None:
        return ZoneStatesOut(day_start=start, now=now, zones=[])
    healthy = await repository.healthy_camera_ids(session, site_id)
    by_zone: dict[uuid.UUID, list[StatePeriodOut]] = {}
    for zone_key, state, started, ended in await repository.state_periods(session, site_id, start):
        by_zone.setdefault(zone_key, []).append(
            StatePeriodOut(state=state, started_at=started, ended_at=ended)  # type: ignore[arg-type]
        )
    out: list[ZoneStateOut] = []
    for zone in await zones.list_for_version(session, version.id):
        periods = by_zone.get(zone.zone_key, [])
        open_period = periods[-1] if periods and periods[-1].ended_at is None else None
        cameras = await zones.camera_ids(session, zone.id)
        seen = any(c in healthy for c in cameras)
        trusted = open_period is not None and seen
        out.append(
            ZoneStateOut(
                zone_key=zone.zone_key,
                name=zone.name,
                min_people=zone.min_people,
                max_people=zone.max_people,
                state=open_period.state if trusted and open_period else UNKNOWN,
                since=open_period.started_at if open_period else None,
                periods=periods,
            )
        )
    return ZoneStatesOut(day_start=start, now=now, zones=out)
