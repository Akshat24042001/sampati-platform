"""Encrypted JSON secrets (blueprint 6.1). AES-GCM, key in a file outside the repo and database."""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

KEY_ENV = "SAMPATI_KEY_FILE"
_KEY_BYTES = 32
_NONCE_BYTES = 12
_MAGIC = b"SMP1"


class SecretStoreError(Exception):
    """Cannot read or decrypt a secret file. The message never holds secret values."""


def default_key_path() -> Path:
    override = os.environ.get(KEY_ENV)
    return Path(override) if override else Path.home() / ".sampati" / "secret.key"


def load_key(key_file: Path | None = None, create: bool = True) -> bytes:
    """Return the 32 byte key, creating the file with random bytes when missing."""
    path = key_file or default_key_path()
    if path.exists():
        key = path.read_bytes()
        if len(key) != _KEY_BYTES:
            raise SecretStoreError("key file has the wrong size")
        return key
    if not create:
        raise SecretStoreError("key file not found")
    path.parent.mkdir(parents=True, exist_ok=True)
    key = os.urandom(_KEY_BYTES)
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "wb") as handle:
        handle.write(key)
    return key


def encrypt_bytes(plain: bytes, key_file: Path | None = None) -> bytes:
    """AES-GCM encrypt: magic + nonce + ciphertext. A new nonce each time."""
    key = load_key(key_file)
    nonce = os.urandom(_NONCE_BYTES)
    return _MAGIC + nonce + AESGCM(key).encrypt(nonce, plain, _MAGIC)


def decrypt_bytes(blob: bytes, key_file: Path | None = None) -> bytes:
    key = load_key(key_file, create=False)
    head = len(_MAGIC) + _NONCE_BYTES
    if not blob.startswith(_MAGIC) or len(blob) <= head:
        raise SecretStoreError("not a secret file")
    try:
        return AESGCM(key).decrypt(blob[len(_MAGIC) : head], blob[head:], _MAGIC)
    except InvalidTag:
        raise SecretStoreError("wrong key or damaged file") from None


def write_secrets(path: Path, data: dict[str, Any], key_file: Path | None = None) -> None:
    blob = encrypt_bytes(json.dumps(data, sort_keys=True).encode("utf-8"), key_file)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(blob)


def read_secrets(path: Path, key_file: Path | None = None) -> dict[str, Any]:
    plain = decrypt_bytes(path.read_bytes(), key_file)
    data = json.loads(plain)
    if not isinstance(data, dict):
        raise SecretStoreError("secret file does not hold a dict")
    return data
