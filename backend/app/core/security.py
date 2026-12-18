"""Password hashing (Argon2), refresh tokens and access tokens (JWT)."""

from __future__ import annotations

import hashlib
import logging
import secrets
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from functools import lru_cache

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerifyMismatchError

from backend.app.core.config import get_settings

logger = logging.getLogger(__name__)

# Fixed values for now. They move to the settings registry in P2-03.
ACCESS_TOKEN_LIFETIME_MINUTES = 15
REFRESH_TOKEN_LIFETIME_DAYS = 7
LOGIN_MAX_FAILED_ATTEMPTS = 5
LOGIN_LOCKOUT_MINUTES = 15
MIN_PASSWORD_LENGTH = 12

JWT_ALGORITHM = "HS256"
REFRESH_TOKEN_BYTES = 32

_hasher = PasswordHasher()


def utcnow() -> datetime:
    return datetime.now(UTC)


def hash_password(password: str) -> str:
    return _hasher.hash(password)


def verify_password(stored_hash: str, password: str) -> bool:
    try:
        return _hasher.verify(stored_hash, password)
    except (VerifyMismatchError, InvalidHashError):
        return False


@lru_cache
def dummy_hash() -> str:
    """Checked when the username does not exist, so a miss takes as long as a wrong password."""
    return _hasher.hash(secrets.token_urlsafe(16))


def new_refresh_token() -> tuple[str, str]:
    """Returns (token for the cookie, hash to store)."""
    token = secrets.token_urlsafe(REFRESH_TOKEN_BYTES)
    return token, hash_refresh_token(token)


def hash_refresh_token(token: str) -> str:
    """Plain SHA-256 is right here: the token is 256 random bits, not a password."""
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


@lru_cache
def _jwt_secret() -> str:
    secret = get_settings().jwt_secret.get_secret_value()
    if not secret:
        logger.warning("SAMPATI_JWT_SECRET is not set. Using a random secret; logins end on restart.")
        secret = secrets.token_urlsafe(48)
    return secret


class TokenError(Exception):
    """The access token is missing, wrong or expired."""


@dataclass(frozen=True)
class AccessClaims:
    user_id: uuid.UUID
    session_id: uuid.UUID


def create_access_token(user_id: uuid.UUID, session_id: uuid.UUID, now: datetime | None = None) -> str:
    issued = now or utcnow()
    payload = {
        "sub": str(user_id),
        "sid": str(session_id),
        "iat": issued,
        "exp": issued + timedelta(minutes=ACCESS_TOKEN_LIFETIME_MINUTES),
    }
    return jwt.encode(payload, _jwt_secret(), algorithm=JWT_ALGORITHM)


def decode_access_token(token: str) -> AccessClaims:
    try:
        data = jwt.decode(
            token, _jwt_secret(), algorithms=[JWT_ALGORITHM], options={"require": ["exp", "sub"]}
        )
        return AccessClaims(user_id=uuid.UUID(data["sub"]), session_id=uuid.UUID(data["sid"]))
    except (jwt.PyJWTError, KeyError, ValueError) as exc:
        raise TokenError("Invalid access token.") from exc
