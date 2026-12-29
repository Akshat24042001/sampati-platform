"""Account details for Telegram, WhatsApp and the AI (D68). Entered on the provider page, stored encrypted,
and used instead of the setup lines on the PC. They are never sent back, only their last 4 characters."""

from __future__ import annotations

from typing import Final

from pydantic import SecretStr
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.core.config import Settings, get_settings
from backend.app.core.errors import NotFoundError
from backend.app.modules.features.models import SiteSecret
from contracts.secret_store import SecretStoreError, decrypt_bytes, encrypt_bytes

AI_KEY: Final = "ai_key"
SECRET: Final = ("telegram_bot_token", "whatsapp_token")
PLAIN: Final = (
    "telegram_chat_id",
    "whatsapp_phone_number_id",
    "whatsapp_to",
    "whatsapp_template",
    "whatsapp_template_language",
)
NAMES: Final = (*SECRET, *PLAIN, AI_KEY)
HINT_LENGTH = 4
MIN_LENGTH_FOR_HINT = 12  # a short value would be given away by its last characters


def hint_of(value: str) -> str:
    return value[-HINT_LENGTH:] if len(value) >= MIN_LENGTH_FOR_HINT else ""


async def rows(session: AsyncSession) -> dict[str, SiteSecret]:
    return {r.name: r for r in await session.scalars(select(SiteSecret))}


async def put(session: AsyncSession, name: str, value: str, by: str) -> None:
    """Set one detail. An empty value takes it away."""
    if name not in NAMES:
        raise NotFoundError("Unknown account detail.")
    row = await session.get(SiteSecret, name)
    value = value.strip()
    if not value:
        if row is not None:
            await session.delete(row)
        return
    blob = encrypt_bytes(value.encode())
    if row is None:
        session.add(SiteSecret(name=name, value=blob, hint=hint_of(value), updated_by=by))
    else:
        row.value, row.hint, row.updated_by = blob, hint_of(value), by


def _read(row: SiteSecret) -> str | None:
    try:
        return decrypt_bytes(row.value).decode()
    except SecretStoreError:
        return None


async def settings_now(session: AsyncSession) -> Settings:
    """The app settings with the details from the provider page put over them."""
    found = {n: _read(r) for n, r in (await rows(session)).items() if n != AI_KEY}
    update = {n: SecretStr(v) if n in SECRET else v for n, v in found.items() if v is not None}
    return get_settings().model_copy(update=update) if update else get_settings()


async def ai_key(session: AsyncSession) -> SecretStr | None:
    row = await session.get(SiteSecret, AI_KEY)
    value = _read(row) if row else None
    return SecretStr(value) if value else None
