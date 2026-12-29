"""The alert settings of a site, read once per round."""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Final, Literal

from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.modules.features import service as features
from backend.app.modules.settings import service as settings_service
from backend.app.modules.settings.service import Scope

AlertApp = Literal["telegram", "whatsapp"]
TELEGRAM: Final = "telegram"
WHATSAPP: Final = "whatsapp"
APPS: tuple[AlertApp, ...] = (TELEGRAM, WHATSAPP)
POLL_KEY = "alert.telegram_poll_seconds"


def enabled_key(app: str) -> str:
    return f"alert.{app}_enabled"


@dataclass(frozen=True)
class Config:
    """The `alert.telegram_*` limits hold for every app; their keys are older than WhatsApp (D63)."""

    enabled: frozenset[str]
    poll: int
    max_age: timedelta
    timeout: float
    retry_wait: int
    photo_wait: timedelta
    send_cleared: bool = False
    max_per_hour: int | None = None
    high_always: bool = True
    summary_every: timedelta = timedelta(hours=1)


async def load(session: AsyncSession, site_id: uuid.UUID) -> Config:
    values = {d.key: v for d, v, _ in await settings_service.effective_all(session, site_id, Scope())}

    given = await features.current(session)

    def number(key: str) -> int:
        return int(values[key] or 0)

    return Config(
        enabled=frozenset(app for app in APPS if values[enabled_key(app)] and given.has(app)),
        poll=number(POLL_KEY),
        max_age=timedelta(minutes=number("alert.telegram_max_age_minutes")),
        timeout=float(number("alert.telegram_timeout_seconds")),
        retry_wait=number("alert.telegram_retry_wait_seconds"),
        photo_wait=timedelta(seconds=number("alert.telegram_photo_wait_seconds")),
        send_cleared=bool(values["alert.telegram_send_cleared"]),
        max_per_hour=number("alert.telegram_max_per_hour"),
        high_always=bool(values["alert.telegram_high_always"]),
        summary_every=timedelta(minutes=number("alert.telegram_summary_minutes")),
    )


async def since(
    session: AsyncSession, site_id: uuid.UUID, app: str, config: Config, now: datetime
) -> datetime:
    """Alerts older than this are not sent: the max age, or the moment the app was switched on."""
    switched = await settings_service.changed_at(session, site_id, enabled_key(app))
    oldest = now - config.max_age
    return max(oldest, switched) if switched else oldest
