"""One message a day about a weak connection (D67), so a person checks the cable. Never one per drop."""

from __future__ import annotations

import logging
import uuid
from datetime import date, datetime
from html import escape
from zoneinfo import ZoneInfo

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.modules.alerts import messages
from backend.app.modules.alerts.channels import Channel
from backend.app.modules.alerts.models import AlertNotice
from backend.app.modules.logs import service as audit
from backend.app.modules.today import camera_status

logger = logging.getLogger(__name__)

ACTOR = "system:alerts"
WEAK = "weak"
NETWORK = "network"


async def _told(session: AsyncSession, site_id: uuid.UUID, day: date) -> set[tuple[str, uuid.UUID]]:
    query = select(AlertNotice.kind, AlertNotice.subject_id).where(
        AlertNotice.site_id == site_id, AlertNotice.day == day
    )
    return set((await session.execute(query)).tuples().all())


async def _due(
    session: AsyncSession, site_id: uuid.UUID, day: date, now: datetime, lang: str
) -> list[tuple[str, uuid.UUID, str]]:
    """(kind, subject, text) still to tell today. A network problem speaks for every camera."""
    found = await camera_status.camera_statuses(session, now=now)
    told = await _told(session, site_id, day)
    texts = messages.words(lang)
    if (NETWORK, site_id) in told:
        return []
    if found.network_problem:
        return [(NETWORK, site_id, texts[NETWORK])]
    return [
        (
            WEAK,
            c.camera_id,
            texts[WEAK].format(subject=escape(c.name), count=c.drops, minutes=found.window_minutes),
        )
        for c in found.cameras
        if c.status == "weak" and (WEAK, c.camera_id) not in told
    ]


async def tell(
    session: AsyncSession, site_id: uuid.UUID, opened: list[Channel], now: datetime, timezone: str, lang: str
) -> None:
    """Counts as told when at least one channel took it."""
    day = now.astimezone(ZoneInfo(timezone)).date()
    for kind, subject, text in await _due(session, site_id, day, now, lang):
        results = [await channel.client.send(text, None) for channel in opened]
        if not any(r.ok for r in results):
            logger.warning("connection message not sent: %s", results[0].error if results else None)
            return
        session.add(AlertNotice(site_id=site_id, kind=kind, subject_id=subject, day=day, sent_at=now))
        await audit.record(
            session,
            action="alert_notice.send",
            entity_type="alert_notice",
            entity_id=str(subject),
            actor_label=ACTOR,
            site_id=site_id,
            new_value={"kind": kind},
        )
        await session.commit()
