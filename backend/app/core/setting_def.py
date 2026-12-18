"""The shape of one declared setting (blueprint 4.1)."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

Level = Literal["site", "camera", "zone", "rule"]
SettingType = Literal["int", "float", "bool", "enum", "str"]
Permission = Literal["owner", "admin"]
Kind = Literal["draft", "immediate"]
Value = int | float | bool | str

# Strongest first: the first level with a stored value wins.
LEVELS_STRONGEST_FIRST: tuple[Level, ...] = ("rule", "zone", "camera", "site")


@dataclass(frozen=True)
class SettingDef:
    key: str
    type: SettingType
    default: Value | None
    levels: tuple[Level, ...]
    minimum: float | None = None
    maximum: float | None = None
    choices: tuple[str, ...] = ()
    permission: Permission = "admin"
    kind: Kind = "immediate"
    risky: bool = False
