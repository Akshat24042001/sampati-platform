"""Zone states for the Today screen (blueprint 3.3, SPEC A4).

A zone is Unknown, never Empty, when no state was recorded, or when no camera covering it is healthy
and seen now. "Seen now" means vision saved the camera's watermark within its read timeout plus the
vision heartbeat, so a stopped or crashed vision process never leaves a stale "Empty" on screen.
Only the camera that writes the zone's state counts (the zone's owner, see zones.owner_camera_id).
The day starts at midnight in the site's time zone; all times are still returned in UTC.
"""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, time, timedelta
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.core.security import utcnow
from backend.app.modules.rules import service as versions
from backend.app.modules.settings import service as settings_service
from backend.app.modules.today import repository
from backend.app.modules.today.schemas import PointOut, StateName, StatePeriodOut, ZoneStateOut, ZoneStatesOut
from backend.app.modules.use_cases import service as use_cases
from backend.app.modules.zones import service as zones
from contracts.rules import zone_limits
from contracts.vision import VISION_HEARTBEAT_SECONDS

UNKNOWN: StateName = "unknown"
READ_TIMEOUT_KEY = "camera.read_timeout_seconds"
# vision and the API run on the same box, so their clocks agree to well under this. A watermark further
# ahead of now is not a live camera (a clip replayed faster than real time) and is not trusted.
CLOCK_SKEW_SECONDS = 2.0


DEFAULT_TIMEZONE = "Asia/Kolkata"


def day_start(now: datetime, timezone: str = "UTC") -> datetime:
    """Midnight of the current day in `timezone`, returned in UTC."""
    try:
        zone = ZoneInfo(timezone)
    except ZoneInfoNotFoundError:
        zone = ZoneInfo(DEFAULT_TIMEZONE)
    local = now.astimezone(zone)
    return datetime.combine(local.date(), time.min, tzinfo=zone).astimezone(UTC)


async def seen_now(session: AsyncSession, site_id: uuid.UUID, now: datetime) -> set[uuid.UUID]:
    """Cameras that are healthy and whose watermark is recent enough to trust."""
    healthy = await repository.healthy_camera_ids(session, site_id)
    seen = await repository.last_seen(session, site_id)
    out: set[uuid.UUID] = set()
    for camera_id in healthy:
        last = seen.get(camera_id)
        if last is None:
            continue
        timeout, _ = await settings_service.effective(session, site_id, READ_TIMEOUT_KEY, camera_id=camera_id)
        window = timedelta(seconds=float(timeout or 0) + VISION_HEARTBEAT_SECONDS)
        if -timedelta(seconds=CLOCK_SKEW_SECONDS) <= now - last <= window:
            out.add(camera_id)
    return out


async def zone_states(session: AsyncSession, *, now: datetime | None = None) -> ZoneStatesOut:
    site_id = await settings_service.require_site(session)
    now = now or utcnow()
    start = day_start(now, await repository.site_timezone(session, site_id) or DEFAULT_TIMEZONE)
    version = await versions.latest_published(session, site_id)
    if version is None:
        return ZoneStatesOut(day_start=start, now=now, zones=[])
    healthy = await seen_now(session, site_id, now)
    by_zone: dict[uuid.UUID, list[StatePeriodOut]] = {}
    for zone_key, state, started, ended in await repository.state_periods(session, site_id, start):
        by_zone.setdefault(zone_key, []).append(
            StatePeriodOut(state=state, started_at=started, ended_at=ended)  # type: ignore[arg-type]
        )
    counts = await repository.latest_counts(session, site_id, start)
    # A zone is only an area (D51): its limits come from its people rules, as vision applies them.
    rules = [rule for _, rule in await use_cases.running_rules(session, version.id)]
    out: list[ZoneStateOut] = []
    for zone in await zones.visible_for_version(session, site_id, version.id):
        periods = by_zone.get(zone.zone_key, [])
        open_period = periods[-1] if periods and periods[-1].ended_at is None else None
        owner = await zones.owner_camera_id(session, zone.id)
        seen = owner is not None and owner in healthy
        trusted = open_period is not None and seen
        state = open_period.state if trusted and open_period else UNKNOWN
        low, high = zone_limits(str(zone.zone_key), rules) or (0, None)
        out.append(
            ZoneStateOut(
                zone_key=zone.zone_key,
                name=zone.name,
                min_people=low,
                max_people=high,
                polygon=[PointOut(x=p["x"], y=p["y"]) for p in zone.polygon],
                camera_id=owner,
                state=state,
                count=None if state == UNKNOWN else counts.get(zone.zone_key),
                since=open_period.started_at if open_period else None,
                periods=periods,
            )
        )
    return ZoneStatesOut(day_start=start, now=now, zones=out)
