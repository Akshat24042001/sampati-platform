from __future__ import annotations

import uuid
from collections.abc import Sequence

from sqlalchemy import delete as sa_delete
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.modules.rules.models import ConfigVersion, Rule


async def get_version(session: AsyncSession, version_id: uuid.UUID) -> ConfigVersion | None:
    return await session.scalar(select(ConfigVersion).where(ConfigVersion.id == version_id))


async def get_version_by_number(
    session: AsyncSession, site_id: uuid.UUID, number: int
) -> ConfigVersion | None:
    return await session.scalar(
        select(ConfigVersion).where(ConfigVersion.site_id == site_id, ConfigVersion.number == number)
    )


async def get_draft(session: AsyncSession, site_id: uuid.UUID) -> ConfigVersion | None:
    return await session.scalar(
        select(ConfigVersion).where(ConfigVersion.site_id == site_id, ConfigVersion.status == "draft")
    )


async def latest_published(session: AsyncSession, site_id: uuid.UUID) -> ConfigVersion | None:
    query = (
        select(ConfigVersion)
        .where(ConfigVersion.site_id == site_id, ConfigVersion.status == "published")
        .order_by(ConfigVersion.number.desc())
        .limit(1)
    )
    return await session.scalar(query)


async def latest_number(session: AsyncSession, site_id: uuid.UUID) -> int:
    top = await session.scalar(select(func.max(ConfigVersion.number)).where(ConfigVersion.site_id == site_id))
    return top or 0


async def add_version(session: AsyncSession, version: ConfigVersion) -> ConfigVersion:
    session.add(version)
    await session.flush()
    return version


async def add_rule(session: AsyncSession, rule: Rule) -> Rule:
    session.add(rule)
    await session.flush()
    return rule


async def list_rules(session: AsyncSession, version_id: uuid.UUID) -> Sequence[Rule]:
    stmt = select(Rule).where(Rule.config_version_id == version_id).order_by(Rule.created_at, Rule.id)
    return (await session.scalars(stmt)).all()


async def rule_key_exists(session: AsyncSession, site_id: uuid.UUID, rule_key: uuid.UUID) -> bool:
    found = await session.scalar(
        select(Rule.id).where(Rule.site_id == site_id, Rule.rule_key == rule_key).limit(1)
    )
    return found is not None


async def get_rule(session: AsyncSession, version_id: uuid.UUID, rule_key: uuid.UUID) -> Rule | None:
    stmt = select(Rule).where(Rule.config_version_id == version_id, Rule.rule_key == rule_key)
    return await session.scalar(stmt)


async def delete_rule(session: AsyncSession, rule: Rule) -> None:
    await session.delete(rule)
    await session.flush()


async def delete_version(session: AsyncSession, version: ConfigVersion) -> None:
    await session.execute(sa_delete(Rule).where(Rule.config_version_id == version.id))
    await session.delete(version)
    await session.flush()


async def list_versions(session: AsyncSession, site_id: uuid.UUID) -> Sequence[ConfigVersion]:
    stmt = select(ConfigVersion).where(ConfigVersion.site_id == site_id).order_by(ConfigVersion.number.desc())
    return (await session.scalars(stmt)).all()


async def newest_by_key(session: AsyncSession, rule_key: uuid.UUID) -> Rule | None:
    query = select(Rule).where(Rule.rule_key == rule_key).order_by(Rule.created_at.desc()).limit(1)
    return await session.scalar(query)
