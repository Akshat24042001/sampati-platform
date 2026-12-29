"""The few settings a client's own people see (D66, D69). The rest are Aivaura's and answer "not found"."""

from __future__ import annotations

from typing import Final

from backend.app.core.errors import NOT_FOUND_MESSAGE, NotFoundError
from backend.app.modules.access.principal import Principal
from backend.app.modules.features.catalog import RANK

# Setting -> the feature it belongs to, or None when every site has it.
CLIENT_KEYS: Final[dict[str, str | None]] = {
    "look.language": None,
    "alert.telegram_enabled": "telegram",
    "alert.whatsapp_enabled": "whatsapp",
    "alert.telegram_send_cleared": None,
    "alert.telegram_max_per_hour": None,
    "alert.telegram_high_always": None,
    "alert.telegram_summary_minutes": None,
    "health.alert_after_seconds": None,
    "health.blocked_enabled": "blocked",
    "health.blocked_amount": "blocked",
    "health.blocked_seconds": "blocked",
    "rules.cooldown_minutes": None,
    "rules.clear_after_seconds": None,
    "permits.max_hours": "permits",
    "privacy.head_blur": None,
}
# Written by a button elsewhere, so not a value for anybody to type.
BUTTON_KEYS: Final = frozenset({"health.learn_view_from"})
# Part of drawing a zone, so open to whoever may edit zones, for one zone at a time.
ZONE_KEYS: Final = frozenset({"zone.count_by", "zone.body_overlap"})


def keys_for(principal: Principal) -> frozenset[str] | None:
    """Settings this person may see. None means all."""
    if principal.technical:
        return None
    return frozenset(
        key
        for key, feature in CLIENT_KEYS.items()
        if feature is None or RANK[principal.features[feature]] > 0
    )


def check(principal: Principal, key: str, *, for_zone: bool) -> None:
    keys = keys_for(principal)
    if keys is None or key in keys:
        return
    if for_zone and key in ZONE_KEYS and RANK[principal.features["zones"]] == RANK["edit"]:
        return
    raise NotFoundError(NOT_FOUND_MESSAGE)
