"""Settings from environment variables (prefix SAMPATI_) and local/dev.env when present."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy.engine import URL

ROOT_DIR = Path(__file__).resolve().parents[3]
DEV_ENV_FILE = ROOT_DIR / "local" / "dev.env"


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
    serve_ui: bool = False  # SAMPATI_SERVE_UI=1 serves frontend/out at / (D29)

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
