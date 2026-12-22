"""Fill a rule's empty alert limits with the site settings (D45). Pure."""

from __future__ import annotations

from collections.abc import Sequence

from contracts.rules import RuleDef

SECONDS_PER_MINUTE = 60


def fill_limits(
    rules: Sequence[RuleDef], cooldown_minutes: float, clear_after_seconds: float
) -> list[RuleDef]:
    """A rule that leaves `cooldown_seconds` or `clear_after_seconds` empty gets the setting."""
    out: list[RuleDef] = []
    for rule in rules:
        update: dict[str, int] = {}
        if rule.cooldown_seconds is None:
            update["cooldown_seconds"] = int(cooldown_minutes * SECONDS_PER_MINUTE)
        if rule.clear_after_seconds is None:
            update["clear_after_seconds"] = int(clear_after_seconds)
        out.append(rule.model_copy(update=update) if update else rule)
    return out
