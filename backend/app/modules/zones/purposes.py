"""What a zone is for (D47), kept in the zone-level setting `zone.type`, and the people it usually has.

The purpose sets the zone's limits when it is saved. A zone saved before D47 has no purpose stored,
so its purpose is read from its limits and nothing changes for it.
"""

from __future__ import annotations

import uuid
from collections.abc import Sequence
from datetime import UTC, datetime, timedelta

from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.core.errors import NotFoundError
from backend.app.core.setting_def import Level
from backend.app.modules.settings import service as settings
from backend.app.modules.zones import repository
from backend.app.modules.zones.models import Zone
from backend.app.modules.zones.schemas import TypicalOut
from contracts.vision import ZonePurpose, read_purpose

PURPOSE_KEY = "zone.type"
SHARE_KEY = "zone.typical_min_known_share"
ZONE_LEVEL: Level = "zone"


async def purpose_of(session: AsyncSession, site_id: uuid.UUID, row: Zone) -> ZonePurpose:
    value, source = await settings.effective(session, site_id, PURPOSE_KEY, zone_id=row.zone_key)
    return read_purpose(value if source == ZONE_LEVEL else None, row.min_people, row.max_people)


def people_of(purpose: ZonePurpose, row: Zone) -> int | None:
    """The number a purpose keeps when only the purpose changes: at least N, or at most N."""
    if purpose == "staffed":
        return row.min_people or None
    if purpose == "capacity":
        return row.max_people or None
    return None


async def store(
    session: AsyncSession,
    site_id: uuid.UUID,
    row: Zone,
    purpose: ZonePurpose,
    actor_label: str,
    actor_user_id: uuid.UUID,
) -> None:
    """Save the purpose as the zone's `zone.type`. The settings service writes the audit entry."""
    value, source = await settings.effective(session, site_id, PURPOSE_KEY, zone_id=row.zone_key)
    if source == ZONE_LEVEL and value == purpose:
        return
    actor = settings.Actor(actor_user_id, actor_label, is_owner=False)
    await settings.set_value(session, actor, PURPOSE_KEY, ZONE_LEVEL, row.zone_key, purpose, None)


async def put_back(
    session: AsyncSession,
    site_id: uuid.UUID,
    rows: Sequence[Zone],
    actor_label: str,
    actor_user_id: uuid.UUID,
) -> None:
    """Make each zone's purpose the one of these rows. None noted means it is read from the limits."""
    for row in rows:
        purpose = read_purpose(row.purpose, row.min_people, row.max_people)
        if purpose != await purpose_of(session, site_id, row):
            await store(session, site_id, row, purpose, actor_label, actor_user_id)


async def typical(
    session: AsyncSession, site_id: uuid.UUID, zone_key: uuid.UUID, days: int, now: datetime | None = None
) -> TypicalOut:
    """People seen over the last days, only in the hours when anyone was there. Unknown is left out."""
    if not await repository.key_exists(session, site_id, zone_key):
        raise NotFoundError("That zone was not found.")
    until = now or datetime.now(UTC)
    since = until - timedelta(days=days)
    total, known, p50, p90, top = await repository.typical_counts(session, site_id, zone_key, since, until)
    share = known / total if total else 0.0
    needed, _ = await settings.effective(session, site_id, SHARE_KEY)
    enough = known > 0 and share >= float(needed or 0)
    return TypicalOut(days=days, known_share=round(share, 3), enough=enough, p50=p50, p90=p90, max=top)
