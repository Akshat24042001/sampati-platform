"""Reading Aivaura's signed feature list (D68). The API and the camera program check it the same way,
so a list edited in the database counts for neither."""

from __future__ import annotations

import base64
import json
from collections.abc import Iterable
from datetime import date
from typing import Any

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

OFF = "off"
ENDS_WITH_PLAN = frozenset({"ai_look"})  # the only extra here that stops on the end date


def verified(public_key: str, body: str, signature: str) -> bool:
    try:
        key = Ed25519PublicKey.from_public_bytes(base64.b64decode(public_key))
        key.verify(base64.b64decode(signature), body.encode())
    except (InvalidSignature, ValueError):
        return False
    return True


def newest(public_key: str, rows: Iterable[tuple[int, str, str]], site_id: str) -> dict[str, Any] | None:
    """The first good list. `rows` are (number, body, signature), newest first. A list counts when it
    is signed, stands at its own number and is for this site."""
    for number, body, signature in rows:
        if not verified(public_key, body, signature):
            continue
        data: dict[str, Any] = json.loads(body)
        if data["number"] == number and data["site"] in (site_id, str(None)):
            return data
    return None


def has(data: dict[str, Any] | None, feature: str, today: date) -> bool:
    """Whether the camera program may run this. `None` means there is a login but no list that counts."""
    if data is None or data["levels"].get(feature, OFF) == OFF:
        return False
    end = data["limits"]["end_date"]
    return not (feature in ENDS_WITH_PLAN and end and today > date.fromisoformat(end))
