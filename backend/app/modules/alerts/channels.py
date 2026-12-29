"""The apps that alerts go to, who gets them, and the test message (D63)."""

from __future__ import annotations

import hashlib
from dataclasses import dataclass

import httpx
from fastapi import status
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.core.config import Settings
from backend.app.core.errors import AppError, NotFoundError
from backend.app.modules.alerts import messages
from backend.app.modules.alerts.config import APPS, TELEGRAM, WHATSAPP, load
from backend.app.modules.alerts.sending import Sender
from backend.app.modules.alerts.telegram import TelegramClient
from backend.app.modules.alerts.whatsapp import Account, WhatsAppClient
from backend.app.modules.features import accounts
from backend.app.modules.logs import service as audit
from backend.app.modules.settings import service as settings_service
from backend.app.modules.settings.service import Actor

KEY_DIGITS = 8
NOT_SET_UP = "This app is not set up yet. Contact Aivaura."
UNKNOWN_APP = "Unknown alert app."


@dataclass(frozen=True)
class Channel:
    """One place alerts go to. A WhatsApp number is a channel of its own, so each number gets every alert
    once, with its own retries and hourly limit."""

    key: str  # alert_jobs.channel
    app: str
    client: Sender


def missing(app: str, settings: Settings) -> list[str]:
    """Names of the lines still to fill in, never their values. Empty when the app is ready."""
    return settings.telegram_missing() if app == TELEGRAM else settings.whatsapp_missing()


def _whatsapp_key(number: str) -> str:
    """A short mark for the number, so jobs and the change log do not hold phone numbers."""
    return f"{WHATSAPP}:{hashlib.sha256(number.encode()).hexdigest()[:KEY_DIGITS]}"


def open_app(
    app: str, settings: Settings, timeout: float, transport: httpx.AsyncBaseTransport | None = None
) -> list[Channel]:
    """The channels of one app. None while its details are missing."""
    if missing(app, settings):
        return []
    if app == TELEGRAM:
        token = settings.telegram_bot_token
        assert token is not None and settings.telegram_chat_id
        client = TelegramClient(token.get_secret_value(), settings.telegram_chat_id, timeout, transport)
        return [Channel(TELEGRAM, TELEGRAM, client)]
    assert settings.whatsapp_token is not None
    account = Account(
        settings.whatsapp_token.get_secret_value(),
        settings.whatsapp_phone_number_id,
        settings.whatsapp_template,
        settings.whatsapp_template_language,
    )
    return [
        Channel(_whatsapp_key(number), WHATSAPP, WhatsAppClient(account, number, timeout, transport))
        for number in settings.whatsapp_numbers()
    ]


async def send_test(
    session: AsyncSession, actor: Actor, app: str, transport: httpx.AsyncBaseTransport | None = None
) -> None:
    """One test message to everyone on this app. Fails with the app's own reason."""
    if app not in APPS:
        raise NotFoundError(UNKNOWN_APP)
    site_id = await settings_service.require_site(session)
    config = await load(session, site_id)
    found = open_app(app, await accounts.settings_now(session), config.timeout, transport)
    if not found:
        raise AppError(NOT_SET_UP, status.HTTP_409_CONFLICT)
    text = messages.words(str(await settings_service.site_value(session, "look.language")))["test"]
    errors = [r.error for r in [await c.client.send(text) for c in found] if not r.ok]
    if errors:
        raise AppError(str(errors[0]), status.HTTP_502_BAD_GATEWAY)
    await audit.record(
        session,
        action="alert_test.send",
        entity_type="alert_app",
        entity_id=app,
        actor_user_id=actor.user_id,
        actor_label=actor.label,
        site_id=site_id,
        new_value={"app": app, "sent_to": len(found)},
    )
