"""Signing the feature list (D68). The private key is worked out from the provider's password each time and
never stored, so nobody can write a new list on this PC without that password."""

from __future__ import annotations

import base64
import os

from argon2.low_level import Type, hash_secret_raw
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat

SALT_BYTES = 16
SEED_BYTES = 32
TIME_COST = 3
MEMORY_KIB = 64 * 1024
LANES = 2


def new_salt() -> str:
    return base64.b64encode(os.urandom(SALT_BYTES)).decode()


def private_key(password: str, salt: str) -> Ed25519PrivateKey:
    seed = hash_secret_raw(
        password.encode(), base64.b64decode(salt), TIME_COST, MEMORY_KIB, LANES, SEED_BYTES, Type.ID
    )
    return Ed25519PrivateKey.from_private_bytes(seed)


def public_text(key: Ed25519PrivateKey) -> str:
    return base64.b64encode(key.public_key().public_bytes(Encoding.Raw, PublicFormat.Raw)).decode()


def sign(key: Ed25519PrivateKey, body: str) -> str:
    return base64.b64encode(key.sign(body.encode())).decode()
