"""Seed is repeatable. A published version is read-only, in the service and in the database."""

from __future__ import annotations

import asyncio
import uuid

import pytest
from sqlalchemy import delete, func, select, update
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.core.errors import ConflictError
from backend.app.modules.cameras.models import Camera
from backend.app.modules.logs.models import AuditLog
from backend.app.modules.rules import service as rules
from backend.app.modules.rules.models import ConfigVersion, Rule
from backend.app.modules.zones import service as zones
from backend.app.modules.zones.models import Zone, ZoneCamera
from backend.tests.appclient import Env, run
from contracts.rules import Compare, RuleDef, Severity
from contracts.vision import Point, ZoneDef
from tools.seed_demo import CAMERA_NAME, CLIP_PATH, RULE_KEY, ZONE_KEY, seed

SQUARE = (Point(x=0, y=0), Point(x=1, y=0), Point(x=1, y=1), Point(x=0, y=1))
TABLES = (Camera, ConfigVersion, Zone, ZoneCamera, Rule, AuditLog)


async def counts(session: AsyncSession) -> list[int]:
    return [await session.scalar(select(func.count()).select_from(t)) or 0 for t in TABLES]


def _counts(db: str) -> list[int]:
    result: list[int] = []

    async def scenario(env: Env) -> None:
        async with env.factory() as session:
            result.extend(await counts(session))

    run(db, scenario)
    return result


def test_seed_twice_gives_the_same_rows(fresh_db: str) -> None:
    first = asyncio.run(seed(fresh_db))
    assert first["version_1"] == "created"
    before = _counts(fresh_db)
    second = asyncio.run(seed(fresh_db))
    assert second["version_1"] == "kept"
    assert (second["site"], second["camera"]) == (first["site"], first["camera"])
    assert _counts(fresh_db) == before
    assert before[:5] == [1, 1, 1, 1, 1]

    async def scenario(env: Env) -> None:
        async with env.factory() as session:
            camera = await session.scalar(select(Camera).where(Camera.name == CAMERA_NAME))
            assert camera is not None
            assert (camera.source_kind, camera.file_path) == ("file", CLIP_PATH)
            zone = await session.scalar(select(Zone).where(Zone.zone_key == ZONE_KEY))
            assert zone is not None
            assert len(zone.polygon) == 4
            rule = await session.scalar(select(Rule).where(Rule.rule_key == RULE_KEY))
            assert rule is not None
            parsed = RuleDef.model_validate(rule.body)
            assert (parsed.measure, parsed.compare, parsed.value, parsed.for_seconds) == (
                "people_in_zone", Compare.LT, 1, 30,
            )  # fmt: skip
            version = await session.scalar(select(ConfigVersion).where(ConfigVersion.number == 1))
            assert version is not None
            assert version.status == "published"
            labels = set(await session.scalars(select(AuditLog.actor_label)))
            assert labels == {"system:seed"}

    run(fresh_db, scenario)


def test_published_version_cannot_be_changed(fresh_db: str) -> None:
    async def scenario(env: Env) -> None:
        async with env.factory() as session:
            version = await session.scalar(select(ConfigVersion).where(ConfigVersion.number == 1))
            assert version is not None
            site_id = version.site_id
            rule_row = await session.scalar(select(Rule).where(Rule.config_version_id == version.id))
            assert rule_row is not None
            existing = rules.parse_rule(rule_row)
            new_rule = RuleDef(
                rule_id=str(uuid.uuid4()), version=1, name="X", measure="people_in_zone",
                compare=Compare.LT, value=1, for_seconds=5, severity=Severity.LOW, cooldown_seconds=0,
            )  # fmt: skip
            with pytest.raises(ConflictError, match="published"):
                await rules.add_rule(session, version.id, new_rule, actor_label="test")
            zone = ZoneDef(
                zone_id=str(uuid.uuid4()), name="Z", polygon=SQUARE, camera_ids=("x",), min_people=0
            )
            with pytest.raises(ConflictError, match="published"):
                await zones.add_zone(session, version.id, zone, actor_label="test")
            with pytest.raises(ConflictError, match="published"):
                await rules.publish(session, version.id, actor_label="test")
            assert existing.version == 1
            version_id = version.id
        # The database itself refuses too, even when the service is bypassed.
        for statement in (
            update(ConfigVersion).where(ConfigVersion.id == version_id).values(created_by="x"),
            delete(ConfigVersion).where(ConfigVersion.id == version_id),
            update(Rule).where(Rule.config_version_id == version_id).values(name="changed"),
            delete(Rule).where(Rule.config_version_id == version_id),
            update(Zone).where(Zone.config_version_id == version_id).values(name="changed"),
            delete(ZoneCamera).where(
                ZoneCamera.zone_id.in_(select(Zone.id).where(Zone.config_version_id == version_id))
            ),
        ):
            async with env.factory() as session:
                with pytest.raises(DBAPIError, match="published version cannot be changed"):
                    await session.execute(statement)
        # Version 1 is still whole.
        async with env.factory() as session:
            assert await session.scalar(select(Rule.name).where(Rule.config_version_id == version_id))
            assert site_id

    asyncio.run(seed(fresh_db))
    run(fresh_db, scenario)


def test_one_draft_at_a_time_and_numbers_go_up(fresh_db: str) -> None:
    async def scenario(env: Env) -> None:
        async with env.factory() as session:
            site_id = await session.scalar(select(ConfigVersion.site_id).limit(1))
            assert site_id is not None
            draft = await rules.create_draft(session, site_id, actor_label="test")
            assert draft.number == 2
            with pytest.raises(ConflictError, match="draft"):
                await rules.create_draft(session, site_id, actor_label="test")
            wrong = RuleDef(
                rule_id=str(uuid.uuid4()), version=1, name="X", measure="people_in_zone",
                compare=Compare.LT, value=1, for_seconds=5, severity=Severity.LOW, cooldown_seconds=0,
            )  # fmt: skip
            with pytest.raises(Exception, match="version"):
                await rules.add_rule(session, draft.id, wrong, actor_label="test")
            await rules.publish(session, draft.id, actor_label="test")
            await session.commit()

    asyncio.run(seed(fresh_db))
    run(fresh_db, scenario)
