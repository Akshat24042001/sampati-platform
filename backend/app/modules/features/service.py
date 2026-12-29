"""What this site has (D68). Read on every request, so a change works at once."""

from __future__ import annotations

import json
import uuid
from dataclasses import asdict, replace
from datetime import date, datetime
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.core.site_models import Site
from backend.app.modules.access.models import Role, User
from backend.app.modules.access.permissions import PROVIDER
from backend.app.modules.features import catalog
from backend.app.modules.features.catalog import Limits, SiteFeatures
from backend.app.modules.features.models import ProviderAccount, SiteFeatureSet
from contracts.features import grants_of, newest

LOOK_BACK = 20  # signed lists tried, newest first, before falling back to the core


async def account(session: AsyncSession) -> ProviderAccount | None:
    return await session.scalar(select(ProviderAccount).limit(1))


async def _provider_user(session: AsyncSession) -> bool:
    query = select(User.id).join(Role, User.role_id == Role.id).where(Role.name == PROVIDER).limit(1)
    return await session.scalar(query) is not None


async def is_managed(session: AsyncSession) -> bool:
    return await account(session) is not None or await _provider_user(session)


def body_of(site_id: uuid.UUID | None, number: int, wanted: SiteFeatures) -> str:
    """The text that is signed. It names the site and the number, so a list cannot be moved or replayed."""
    limits, sold = wanted.limits, wanted.use_cases
    end = limits.end_date.isoformat() if limits.end_date else None
    return json.dumps(
        {
            "site": str(site_id),
            "number": number,
            "plan": wanted.plan,
            "levels": dict(wanted.levels),
            "limits": {"cameras": limits.cameras, "users": limits.users, "end_date": end},
            "use_cases": None if sold is None else {key: asdict(grant) for key, grant in sold.items()},
            "hidden_tabs": sorted(wanted.hidden_tabs),
        },
        sort_keys=True,
    )


def _parse(data: dict[str, Any]) -> SiteFeatures:
    limits = data["limits"]
    end = date.fromisoformat(limits["end_date"]) if limits["end_date"] else None
    return SiteFeatures(
        levels=catalog.clean_levels(data["levels"]),
        limits=Limits(limits["cameras"], limits["users"], end),
        plan=data["plan"],
        number=data["number"],
        use_cases=grants_of(data),
        hidden_tabs=frozenset(data.get("hidden_tabs", ())) & frozenset(catalog.TABS),
    )


async def granted(session: AsyncSession) -> SiteFeatures:
    """The newest list with a good signature, as Aivaura set it. Without one, only the core."""
    provider = await account(session)
    if provider is None:
        return SiteFeatures(dict(catalog.CORE)) if await _provider_user(session) else catalog.UNMANAGED
    site_id = await session.scalar(select(Site.id).order_by(Site.created_at, Site.id).limit(1))
    query = select(SiteFeatureSet).order_by(SiteFeatureSet.number.desc()).limit(LOOK_BACK)
    rows = [(row.number, row.body, row.signature) for row in await session.scalars(query)]
    found = newest(provider.public_key, rows, str(site_id))
    return _parse(found) if found else SiteFeatures(dict(catalog.CORE))


async def current(session: AsyncSession, today: date | None = None) -> SiteFeatures:
    """`granted`, with the extras closed once the end date has passed."""
    found = catalog.without_tabs(await granted(session))
    end = found.limits.end_date
    if end is None or (today or datetime.now().date()) <= end:
        return found
    levels = {
        name: catalog.lower(level, catalog.ENDED.get(name, level)) for name, level in found.levels.items()
    }
    return replace(found, levels=levels)


async def last_number(session: AsyncSession) -> int:
    return int(await session.scalar(select(func.max(SiteFeatureSet.number))) or 0)
