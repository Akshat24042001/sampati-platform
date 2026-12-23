"""Whether an area is watched or ignored (D51), kept in the zone-level setting `zone.type`.

A zone is only an area; what should happen there lives in rules. `ignore` means people in the area
are never counted (D47). Values saved before D51 are read as watched areas.
"""

from __future__ import annotations

import uuid
from collections.abc import Sequence

from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.core.setting_def import Level
from backend.app.modules.settings import service as settings
from backend.app.modules.zones.models import Zone
from contracts.vision import IGNORE_KIND, ZoneKind, read_kind

KIND_KEY = "zone.type"
ZONE_LEVEL: Level = "zone"


async def kind_of(session: AsyncSession, site_id: uuid.UUID, row: Zone) -> ZoneKind:
    value, source = await settings.effective(session, site_id, KIND_KEY, zone_id=row.zone_key)
    return read_kind(value if source == ZONE_LEVEL else None)


def kind_for(ignored: bool) -> ZoneKind:
    return IGNORE_KIND if ignored else "watch"


async def store(
    session: AsyncSession,
    site_id: uuid.UUID,
    row: Zone,
    kind: ZoneKind,
    actor_label: str,
    actor_user_id: uuid.UUID,
) -> None:
    """Save the kind as the zone's `zone.type`. The settings service writes the audit entry."""
    if kind == await kind_of(session, site_id, row):
        return
    actor = settings.Actor(actor_user_id, actor_label, is_owner=False)
    await settings.set_value(session, actor, KIND_KEY, ZONE_LEVEL, row.zone_key, kind, None)


async def put_back(
    session: AsyncSession,
    site_id: uuid.UUID,
    rows: Sequence[Zone],
    actor_label: str,
    actor_user_id: uuid.UUID,
) -> None:
    """Make each zone watched or ignored as noted on these version rows (Undo)."""
    for row in rows:
        await store(session, site_id, row, read_kind(row.purpose), actor_label, actor_user_id)
