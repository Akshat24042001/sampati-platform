"""provider_accounts, site_feature_sets, site_secrets (D68). Migration 0026."""

from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import BigInteger, DateTime, ForeignKey, Integer, LargeBinary, String, func
from sqlalchemy.orm import Mapped, mapped_column

from backend.app.core.database import Base


class ProviderAccount(Base):
    """Aivaura's own login on this PC. One row. The private signing key is never stored."""

    __tablename__ = "provider_accounts"

    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"), primary_key=True)
    public_key: Mapped[str] = mapped_column(String(64))
    key_salt: Mapped[str] = mapped_column(String(64))
    totp_secret: Mapped[bytes] = mapped_column(LargeBinary)  # encrypted with the PC's key file
    last_step: Mapped[int] = mapped_column(BigInteger, default=0)  # a used code never works twice
    recovery_hash: Mapped[str | None] = mapped_column(String(255), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class SiteFeatureSet(Base):
    """What the site has, signed. Rows are only added, so an edited one falls back to the one before."""

    __tablename__ = "site_feature_sets"

    number: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=False)
    body: Mapped[str] = mapped_column(String(4000))  # the exact text that was signed
    signature: Mapped[str] = mapped_column(String(128))
    created_by: Mapped[str] = mapped_column(String(100))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class SiteSecret(Base):
    """Account details entered on the provider page. Encrypted; `hint` is the last 4 characters."""

    __tablename__ = "site_secrets"

    name: Mapped[str] = mapped_column(String(50), primary_key=True)
    value: Mapped[bytes] = mapped_column(LargeBinary)
    hint: Mapped[str] = mapped_column(String(8))
    updated_by: Mapped[str] = mapped_column(String(100))
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )
