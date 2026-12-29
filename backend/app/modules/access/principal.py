"""Who is signed in and what they reach: role, then the site's features, then the client admin's choice."""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field

from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.modules.access import permissions as p
from backend.app.modules.access.models import User
from backend.app.modules.features import catalog
from backend.app.modules.features import service as features

# Only these roles can be held to some cameras. An Owner or Admin looks after the whole site.
LIMITED_ROLES = (p.SUPERVISOR, p.VIEWER)
# Changing the site's setup reaches every camera, so a person held to some cameras cannot do it.
WHOLE_SITE = frozenset({p.CAMERAS_EDIT, p.CAMERAS_MANAGE, p.ZONES_MANAGE, p.RULES_MANAGE, p.PPE_MANAGE})


@dataclass(frozen=True)
class Principal:
    user_id: uuid.UUID
    session_id: uuid.UUID
    username: str
    role: str
    permissions: frozenset[str]
    features: dict[str, catalog.Level] = field(default_factory=lambda: dict(catalog.UNMANAGED.levels))
    withheld: frozenset[str] = frozenset()  # the role has it, the site or this person was not given it
    technical: bool = True  # sees addresses and tuning: Aivaura, or a site without Aivaura's login
    cameras: frozenset[uuid.UUID] | None = None  # None is every camera
    hidden_tabs: frozenset[str] = frozenset()

    @property
    def is_provider(self) -> bool:
        return self.role == p.PROVIDER

    @property
    def is_owner(self) -> bool:
        return self.role in (p.OWNER, p.PROVIDER)

    def sees(self, camera_id: uuid.UUID) -> bool:
        return self.cameras is None or camera_id in self.cameras


def limited_cameras(user: User) -> frozenset[uuid.UUID] | None:
    if user.camera_ids is None or user.role.name not in LIMITED_ROLES:
        return None
    return frozenset(uuid.UUID(c) for c in user.camera_ids)


async def build(session: AsyncSession, user: User, session_id: uuid.UUID) -> Principal:
    allowed = frozenset(row.permission for row in user.role.permissions)
    if user.role.name == p.PROVIDER:
        return Principal(user.id, session_id, user.username, user.role.name, allowed)
    site = await features.current(session)
    levels = catalog.for_person(site, user.features)
    withheld = catalog.held_back(allowed, levels) | (allowed & catalog.tab_permissions(site))
    cameras = limited_cameras(user)
    if cameras is not None:
        withheld |= allowed & WHOLE_SITE
    return Principal(
        user.id,
        session_id,
        user.username,
        user.role.name,
        allowed - withheld,
        levels,
        withheld,
        technical=not site.managed,
        cameras=cameras,
        hidden_tabs=site.hidden_tabs,
    )
