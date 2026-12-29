"""How each camera is doing, in words that hold still (D67).

A weak network drops every camera for a few seconds again and again. The counts are right to say Unknown
in that moment, but a screen that jumps between Healthy and Can't see helps nobody. So a short drop reads
"reconnecting", a camera that keeps dropping reads "weak" until it has been steady for the whole window,
and "cannot see" is kept for a drop that lasts or a picture that is really wrong. None of this changes a
count: a zone whose camera is not seen stays Unknown, never Empty.
"""

from __future__ import annotations

import uuid
from collections import defaultdict
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta

from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.core.security import utcnow
from backend.app.modules.cameras import service as cameras
from backend.app.modules.settings import service as settings_service
from backend.app.modules.today import repository
from backend.app.modules.today.schemas import (
    CamerasStatusOut,
    CameraStatusName,
    CameraStatusOut,
    ZoneStatesOut,
)
from backend.app.modules.today.service import seen_now
from contracts.vision import HealthReason

GRACE_KEY = "camera.reconnect_grace_seconds"
DROPS_KEY = "camera.weak_drops"
WINDOW_KEY = "camera.weak_minutes"
NO_PICTURE = HealthReason.NO_FRAMES.value
BLOCKED = HealthReason.BLOCKED.value
MIN_CAMERAS_FOR_NETWORK = 2  # one camera on its own is that camera's problem, not the network's


@dataclass(frozen=True)
class Period:
    healthy: bool
    reason: str | None
    started_at: datetime
    ended_at: datetime | None


@dataclass(frozen=True)
class Limits:
    grace: timedelta
    drops: int
    window: timedelta


def judge(
    periods: Sequence[Period], seen: bool, last_seen: datetime | None, limits: Limits, now: datetime
) -> tuple[CameraStatusName, str | None, datetime | None, int]:
    """(status, reason, since, drops in the window) of one camera that is switched on. Oldest period first."""
    drops = sum(1 for p in periods if not p.healthy and p.reason == NO_PICTURE)
    current = periods[-1] if periods and periods[-1].ended_at is None else None
    weak = drops >= limits.drops
    if seen and current is not None and current.reason == BLOCKED:
        return "cannot_see", BLOCKED, current.started_at, drops
    if seen:
        return ("weak" if weak else "healthy"), None, None, drops
    if current is None and last_seen is None:
        return "starting", None, None, drops
    if current is not None and not current.healthy:
        reason, since = current.reason or NO_PICTURE, current.started_at
    else:  # the last word was healthy, but nothing has arrived since
        reason, since = NO_PICTURE, last_seen or (current.started_at if current else now)
    if reason == NO_PICTURE and now - since <= limits.grace:
        return ("weak" if weak else "reconnecting"), reason, since, drops
    return "cannot_see", reason, since, drops


def network_down(rows: Sequence[CameraStatusOut]) -> bool:
    """Every camera that is switched on keeps dropping, or is gone for want of a picture: look at the
    network. One short blip of all of them is not enough, or the notice itself would come and go."""
    on = [r for r in rows if r.status not in ("off", "starting")]
    troubled = [r for r in on if r.status == "weak" or (r.status == "cannot_see" and r.reason == NO_PICTURE)]
    return len(on) >= MIN_CAMERAS_FOR_NETWORK and len(troubled) == len(on)


async def _limits(session: AsyncSession) -> Limits:
    async def number(key: str) -> int:
        return int(await settings_service.site_value(session, key))

    return Limits(
        timedelta(seconds=await number(GRACE_KEY)),
        await number(DROPS_KEY),
        timedelta(minutes=await number(WINDOW_KEY)),
    )


async def camera_statuses(session: AsyncSession, *, now: datetime | None = None) -> CamerasStatusOut:
    site_id = await settings_service.require_site(session)
    now = now or utcnow()
    limits = await _limits(session)
    periods: dict[uuid.UUID, list[Period]] = defaultdict(list)
    rows_seen = await repository.health_periods(session, site_id, now - limits.window)
    for camera_id, healthy, reason, started_at, ended_at in rows_seen:
        periods[camera_id].append(Period(healthy, reason, started_at, ended_at))
    seen = await seen_now(session, site_id, now)
    last = await repository.last_seen(session, site_id)
    rows: list[CameraStatusOut] = []
    for camera in await cameras.list_all(session, site_id):
        if not camera.enabled:
            rows.append(CameraStatusOut(camera_id=camera.id, name=camera.name, status="off"))
            continue
        status, reason, since, drops = judge(
            periods[camera.id], camera.id in seen, last.get(camera.id), limits, now
        )
        rows.append(
            CameraStatusOut(
                camera_id=camera.id, name=camera.name, status=status, reason=reason, since=since, drops=drops
            )
        )
    minutes = int(limits.window.total_seconds() // 60)
    return CamerasStatusOut(cameras=rows, network_problem=network_down(rows), window_minutes=minutes)


async def with_connection(session: AsyncSession, states: ZoneStatesOut) -> ZoneStatesOut:
    """Zones whose camera is only in a short drop say so, instead of Can't see. The state stays Unknown."""
    short = {
        c.camera_id
        for c in (await camera_statuses(session, now=states.now)).cameras
        if c.status in ("reconnecting", "weak")
    }
    for zone in states.zones:
        zone.reconnecting = zone.state == "unknown" and zone.camera_id in short
    return states
