"""The AI second look (D70). Off unless Aivaura gave the feature, a key was entered, and the camera program
itself already found a blocker. It only adds a line to the alert: it never stops, delays or closes one."""

from __future__ import annotations

import logging
import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path
from typing import Final

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.modules.ai_look import ask
from backend.app.modules.ai_look.models import AiLook
from backend.app.modules.features import accounts
from backend.app.modules.features import service as features
from backend.app.modules.logs import service as audit
from backend.app.modules.settings import service as settings_service

logger = logging.getLogger(__name__)

FEATURE: Final = "ai_look"
ACTOR: Final = "system:alerts"
PER_DAY_KEY: Final = "health.ai_look_per_day"
TIMEOUT_KEY: Final = "health.ai_look_timeout_seconds"
RUPEES_KEY: Final = "health.rupees_per_dollar"
DAY: Final = timedelta(days=1)
MONTH: Final = timedelta(days=30)
UNNAMED: Final = frozenset({"other", ask.NOTHING})


@dataclass(frozen=True)
class Use:
    questions: int
    unanswered: int
    rupees: float


async def _asked_since(session: AsyncSession, since: datetime) -> int:
    return int(await session.scalar(select(func.count()).where(AiLook.asked_at > since)) or 0)


async def what_blocks(
    session: AsyncSession, site_id: uuid.UUID, incident_id: uuid.UUID, picture: Path | None, now: datetime
) -> str | None:
    """The thing in front of the camera, or None. Asks at most once for an alert."""
    known = await session.get(AiLook, incident_id)
    if known is not None:
        return None if known.thing in UNNAMED else known.thing
    if picture is None or not (await features.current(session)).has(FEATURE):
        return None
    key = await accounts.ai_key(session)
    limit = int(await settings_service.site_value(session, PER_DAY_KEY) or 0)
    if key is None or await _asked_since(session, now - DAY) >= limit:
        return None
    timeout = float(await settings_service.site_value(session, TIMEOUT_KEY) or 0)
    answer = await ask.ask(key, picture.read_bytes(), timeout)
    if answer.error:
        logger.warning("AI look gave no answer: %s", answer.error)
    session.add(
        AiLook(
            incident_id=incident_id,
            site_id=site_id,
            asked_at=now,
            thing=answer.thing,
            input_tokens=answer.input_tokens,
            output_tokens=answer.output_tokens,
            error=answer.error,
        )
    )
    await audit.record(
        session,
        action="ai_look.ask",
        entity_type="incident",
        entity_id=str(incident_id),
        actor_label=ACTOR,
        site_id=site_id,
        new_value={"thing": answer.thing, "error": answer.error},
    )
    return None if answer.thing in UNNAMED else answer.thing


async def use(session: AsyncSession, now: datetime) -> Use:
    """The last 30 days, for the provider page. Aivaura's own estimate; the Claude bill is what counts."""
    row = (
        await session.execute(
            select(
                func.count(),
                func.count(AiLook.error),
                func.coalesce(func.sum(AiLook.input_tokens), 0),
                func.coalesce(func.sum(AiLook.output_tokens), 0),
            ).where(AiLook.asked_at > now - MONTH)
        )
    ).one()
    rate = float(await settings_service.site_value(session, RUPEES_KEY) or 0)
    return Use(int(row[0]), int(row[1]), round(ask.dollars(int(row[2]), int(row[3])) * rate, 2))
