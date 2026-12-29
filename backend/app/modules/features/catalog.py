"""The features that can be given or held back, the ready-made plans, and what each permission needs (D68).

Today, Live and Alerts are not here: every site always has them.
"""

from __future__ import annotations

from dataclasses import dataclass, field, replace
from datetime import date
from typing import Final, Literal

from backend.app.modules.access import permissions as p
from contracts.features import Grant

Level = Literal["off", "view", "edit"]
RANK: Final[dict[str, int]] = {"off": 0, "view": 1, "edit": 2}
ON_OFF: Final[tuple[Level, ...]] = ("off", "edit")
VIEW_ONLY: Final[tuple[Level, ...]] = ("off", "view")
ALWAYS_SEEN: Final[tuple[Level, ...]] = ("view", "edit")  # Today and Live are built on these

FEATURES: Final[dict[str, tuple[Level, ...]]] = {
    "reports": VIEW_ONLY,
    "cameras": ALWAYS_SEEN,
    "zones": ALWAYS_SEEN,
    "rules": ALWAYS_SEEN,
    "permits": ("off", "view", "edit"),
    "ppe": ON_OFF,
    "blocked": ON_OFF,
    "ai_look": ON_OFF,
    "telegram": ON_OFF,
    "whatsapp": ON_OFF,
    "training": ON_OFF,
    "detection": VIEW_ONLY,
}
# A person can be given less of these. The rest belong to the site as a whole.
PERSONAL: Final = ("reports", "cameras", "zones", "rules", "permits", "ppe", "training", "detection")
CORE: Final[dict[str, Level]] = {name: levels[0] for name, levels in FEATURES.items()}

PLANS: Final[dict[str, dict[str, Level]]] = {
    "basic": {**CORE, "reports": "view", "blocked": "edit", "telegram": "edit"},
    "safety": {
        **CORE,
        "reports": "view",
        "blocked": "edit",
        "telegram": "edit",
        "permits": "edit",
        "ppe": "edit",
    },
    "full": {
        **CORE,
        "reports": "view",
        "blocked": "edit",
        "telegram": "edit",
        "whatsapp": "edit",
        "permits": "edit",
        "ppe": "edit",
        "zones": "edit",
        "rules": "edit",
    },
}
START_PLAN: Final = "basic"
# After the end date these close. Alerts, the safety kit and messages go on: safety never stops.
ENDED: Final[dict[str, Level]] = {
    "reports": "off",
    "cameras": "view",
    "zones": "view",
    "rules": "view",
    "permits": "view",
    "ai_look": "off",
    "training": "off",
    "detection": "off",
}

NEEDS: Final[dict[str, tuple[str, Level]]] = {
    p.REPORTS_VIEW: ("reports", "view"),
    p.CAMERAS_EDIT: ("cameras", "edit"),
    p.CAMERAS_MANAGE: ("cameras", "edit"),
    p.CAMERAS_DETECTION_VIEW: ("detection", "view"),
    p.ZONES_MANAGE: ("zones", "edit"),
    p.RULES_MANAGE: ("rules", "edit"),
    p.PERMITS_VIEW: ("permits", "view"),
    p.PERMITS_MANAGE: ("permits", "edit"),
    p.PPE_MANAGE: ("ppe", "edit"),
    p.TRAINING_MANAGE: ("training", "edit"),
}


# Menu entries that can be taken away. Today and Alerts always stay; the others follow their feature.
TABS: Final = ("live", "cameras", "zones", "rules", "users", "changes", "settings")
TAB_LEVELS: Final = frozenset({"cameras", "zones", "rules"})  # without the tab nothing can be changed there
TAB_PERMISSIONS: Final[dict[str, frozenset[str]]] = {
    "users": frozenset({p.USERS_MANAGE}),
    "changes": frozenset({p.AUDIT_VIEW}),
    "settings": frozenset({p.SETTINGS_VIEW, p.SETTINGS_EDIT, p.SETTINGS_MANAGE}),
}


@dataclass(frozen=True)
class Limits:
    cameras: int | None = None
    users: int | None = None
    end_date: date | None = None


@dataclass(frozen=True)
class SiteFeatures:
    """What the site has now. `managed` is False until Aivaura's login exists: then nothing is held back."""

    levels: dict[str, Level]
    limits: Limits = field(default_factory=Limits)
    plan: str = "custom"
    managed: bool = True
    number: int = 0
    use_cases: dict[str, Grant] | None = None  # None: not sold by use case, any rule can be made (D73)
    hidden_tabs: frozenset[str] = frozenset()

    def has(self, feature: str, level: Level = "view") -> bool:
        return RANK[self.levels.get(feature, "off")] >= RANK[level]


UNMANAGED: Final = SiteFeatures({k: v[-1] for k, v in FEATURES.items()}, plan="full", managed=False)


def lower(first: Level, second: Level) -> Level:
    return first if RANK[first] <= RANK[second] else second


def clean_levels(given: dict[str, str]) -> dict[str, Level]:
    """Every feature with a level it can have. Anything missing or odd is the lowest."""
    out: dict[str, Level] = {}
    for name, levels in FEATURES.items():
        out[name] = next((lv for lv in levels if lv == given.get(name)), levels[0])
    return out


def without_tabs(site: SiteFeatures) -> SiteFeatures:
    """A hidden Cameras, Zones or Rules page also cannot be changed through the API."""
    held = TAB_LEVELS & site.hidden_tabs
    levels = {name: lower(level, "view") if name in held else level for name, level in site.levels.items()}
    return replace(site, levels=levels)


def tab_permissions(site: SiteFeatures) -> frozenset[str]:
    return frozenset().union(*(TAB_PERMISSIONS.get(tab, frozenset()) for tab in site.hidden_tabs))


def for_person(site: SiteFeatures, own: dict[str, str] | None) -> dict[str, Level]:
    """The site's features, lowered by what the client's admin chose for this person. Never raised."""
    if own is None:
        return dict(site.levels)
    mine = clean_levels({**site.levels, **{k: v for k, v in own.items() if k in PERSONAL}})
    return {name: lower(site.levels[name], mine[name]) for name in FEATURES}


def held_back(permissions: frozenset[str], levels: dict[str, Level]) -> frozenset[str]:
    """Permissions the role has but the features do not reach."""
    return frozenset(
        name for name in permissions if name in NEEDS and RANK[levels[NEEDS[name][0]]] < RANK[NEEDS[name][1]]
    )
