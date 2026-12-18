"""The settings registry: declared keys, the startup check and value checking (blueprint 4.1)."""

from __future__ import annotations

from backend.app.core.registry_defs import SETTING_DEFS
from backend.app.core.setting_def import SettingDef, Value


class RegistryError(Exception):
    """The declaration list itself is wrong. Raised at import, so the app never starts with it."""


def check_defs(defs: tuple[SettingDef, ...]) -> dict[str, SettingDef]:
    """Keys are unique and every default sits inside its own limits."""
    found: dict[str, SettingDef] = {}
    for d in defs:
        if d.key in found:
            raise RegistryError(f"Setting key declared twice: {d.key}")
        if d.default is not None:
            try:
                check_value(d, d.default)
            except ValueError as exc:
                raise RegistryError(f"Default of {d.key} is not valid: {exc}") from exc
        found[d.key] = d
    return found


def _number(d: SettingDef, value: object) -> int | float:
    if isinstance(value, bool) or not isinstance(value, int | float):
        raise ValueError("Enter a number.")
    if d.type == "int":
        if isinstance(value, float) and not value.is_integer():
            raise ValueError("Enter a whole number.")
        value = int(value)
    else:
        value = float(value)
    if d.minimum is not None and value < d.minimum:
        raise ValueError(f"Must be at least {_show(d.minimum)}.")
    if d.maximum is not None and value > d.maximum:
        raise ValueError(f"Must be at most {_show(d.maximum)}.")
    return value


def _show(number: float) -> str:
    return str(int(number)) if float(number).is_integer() else str(number)


def check_value(d: SettingDef, value: object) -> Value:
    """Return the value in its stored type, or raise ValueError with a plain message."""
    if d.type in ("int", "float"):
        return _number(d, value)
    if d.type == "bool":
        if not isinstance(value, bool):
            raise ValueError("Choose on or off.")
        return value
    if not isinstance(value, str):
        raise ValueError("Enter text.")
    if d.type == "enum" and value not in d.choices:
        raise ValueError("Choose one of: " + ", ".join(d.choices) + ".")
    return value


REGISTRY: dict[str, SettingDef] = check_defs(SETTING_DEFS)


def get(key: str) -> SettingDef | None:
    return REGISTRY.get(key)


def default_of(key: str) -> Value | None:
    return REGISTRY[key].default
