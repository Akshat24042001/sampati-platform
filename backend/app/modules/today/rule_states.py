"""What each published rule is doing right now, for the Rules screen.

A rule whose camera cannot be seen is "cannot_see", never "watching".
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import datetime
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.core.security import utcnow
from backend.app.modules.incidents import service as incidents
from backend.app.modules.permits import service as permits
from backend.app.modules.rules import service as versions
from backend.app.modules.settings import service as settings_service
from backend.app.modules.today import repository
from backend.app.modules.today.schemas import RuleStateName, RuleStateOut
from backend.app.modules.today.service import DEFAULT_TIMEZONE, seen_now
from backend.app.modules.use_cases import service as use_cases
from backend.app.modules.zones import service as zones
from contracts.rules import RuleDef, in_window


@dataclass(frozen=True)
class Now:
    local: datetime
    permit_zones: set[str]
    alerting: set[uuid.UUID]
    seen_zones: set[str]
    seen_cameras: set[str]


def state_of(rule_key: uuid.UUID, rule: RuleDef, now: Now) -> RuleStateName:
    """The first that applies: switched off, outside its hours, held by a permit, alert, sight."""
    if not rule.enabled:
        return "off"
    if not in_window(rule.window, now.local):
        return "outside_hours"
    open_permit = any(z in now.permit_zones for z in rule.zone_ids)
    if rule.permit == "without" and open_permit:
        return "permit_open"
    if rule.permit == "with" and not open_permit:
        return "no_permit"
    if rule_key in now.alerting:
        return "alerting"
    watched = [z in now.seen_zones for z in rule.zone_ids]
    watched += [c in now.seen_cameras for c in rule.camera_ids]
    return "watching" if watched and all(watched) else "cannot_see"


def _local(now: datetime, timezone: str) -> datetime:
    try:
        return now.astimezone(ZoneInfo(timezone))
    except ZoneInfoNotFoundError:
        return now.astimezone(ZoneInfo(DEFAULT_TIMEZONE))


async def rule_states(
    session: AsyncSession, subjects: frozenset[uuid.UUID] | None = None, *, now: datetime | None = None
) -> list[RuleStateOut]:
    """`subjects` are the zones and cameras this person may see. None means all."""
    site_id = await settings_service.require_site(session)
    now = now or utcnow()
    version = await versions.latest_published(session, site_id)
    if version is None:
        return []
    cameras = await seen_now(session, site_id, now)
    seen_zones: set[str] = set()
    for zone in await zones.visible_for_version(session, site_id, version.id):
        if await zones.owner_camera_id(session, zone.id) in cameras:
            seen_zones.add(str(zone.zone_key))
    at = Now(
        local=_local(now, await repository.site_timezone(session, site_id) or DEFAULT_TIMEZONE),
        permit_zones={str(z) for z in await permits.open_zone_keys(session, site_id, now)},
        alerting=await incidents.open_rule_keys(session, site_id),
        seen_zones=seen_zones,
        seen_cameras={str(c) for c in cameras},
    )
    allowed = None if subjects is None else {str(s) for s in subjects}
    return [
        RuleStateOut(rule_key=key, state=state_of(key, rule, at))
        for key, rule in await use_cases.running_rules(session, version.id)
        if allowed is None or allowed & {*rule.zone_ids, *rule.camera_ids}
    ]
