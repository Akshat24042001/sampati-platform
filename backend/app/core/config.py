"""Settings from environment variables (prefix SAMPATI_) and local/dev.env when present."""

from __future__ import annotations

import re
from functools import lru_cache
from pathlib import Path

from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy.engine import URL

ROOT_DIR = Path(__file__).resolve().parents[3]
DEV_ENV_FILE = ROOT_DIR / "local" / "dev.env"

PHONE_NUMBER = re.compile(r"\+[1-9]\d{7,14}")  # + and country code


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="SAMPATI_", env_file=DEV_ENV_FILE, extra="ignore")

    db_host: str = "127.0.0.1"
    db_port: int = 5433
    db_name: str = "sampati"
    owner_user: str = "sampati_owner"
    owner_password: SecretStr = SecretStr("")
    app_user: str = "sampati_app"
    app_password: SecretStr = SecretStr("")
    vision_user: str = "sampati_vision"
    vision_password: SecretStr = SecretStr("")
    jwt_secret: SecretStr = SecretStr("")
    log_level: str = "INFO"
    # Telegram alerts (D39). The token is a secret: never log it, never put it in a reply.
    telegram_bot_token: SecretStr | None = None
    telegram_chat_id: str | None = None
    # WhatsApp alerts through the official Cloud API (D63). The token is a secret too.
    whatsapp_token: SecretStr | None = None
    whatsapp_phone_number_id: str = ""  # Meta's id of the sending number, not the number itself
    whatsapp_to: str = ""  # who gets alerts: +919812345678,+919812345679
    whatsapp_template: str = "sampati_alert"
    whatsapp_template_language: str = "en"
    public_url: str = "http://127.0.0.1:8000"  # base of the links in alert messages
    serve_ui: bool = False  # SAMPATI_SERVE_UI=1 serves frontend/out at / (D29)

    def telegram_missing(self) -> list[str]:
        """Names of the Telegram lines still to fill in. Empty when Telegram is ready."""
        token = self.telegram_bot_token
        ready = {
            "SAMPATI_TELEGRAM_BOT_TOKEN": bool(token and token.get_secret_value().strip()),
            "SAMPATI_TELEGRAM_CHAT_ID": bool(self.telegram_chat_id),
        }
        return [name for name, done in ready.items() if not done]

    def whatsapp_numbers(self) -> list[str]:
        """The numbers to send to, each once, as + and digits. Empty when any of them is not written with
        its + and country code: without them WhatsApp could send to a stranger."""
        written = [re.sub(r"[\s().-]", "", part) for part in self.whatsapp_to.split(",") if part.strip()]
        if not all(PHONE_NUMBER.fullmatch(number) for number in written):
            return []
        return list(dict.fromkeys(written))

    def whatsapp_missing(self) -> list[str]:
        """Names of the WhatsApp lines that are empty or wrong. Empty when WhatsApp is ready."""
        token = self.whatsapp_token
        ready = {
            "SAMPATI_WHATSAPP_TOKEN": bool(token and token.get_secret_value().strip()),
            "SAMPATI_WHATSAPP_PHONE_NUMBER_ID": bool(re.fullmatch(r"\d+", self.whatsapp_phone_number_id)),
            "SAMPATI_WHATSAPP_TO": bool(self.whatsapp_numbers()),
            "SAMPATI_WHATSAPP_TEMPLATE": bool(re.fullmatch(r"[a-z0-9_]+", self.whatsapp_template)),
            "SAMPATI_WHATSAPP_TEMPLATE_LANGUAGE": bool(self.whatsapp_template_language),
        }
        return [name for name, done in ready.items() if not done]

    def database_url(self, *, owner: bool = False, database: str | None = None) -> URL:
        """Async URL for the app role, or the owner role (migrations)."""
        user = self.owner_user if owner else self.app_user
        password = self.owner_password if owner else self.app_password
        return URL.create(
            "postgresql+asyncpg",
            username=user,
            password=password.get_secret_value(),
            host=self.db_host,
            port=self.db_port,
            database=database or self.db_name,
        )


@lru_cache
def get_settings() -> Settings:
    return Settings()
