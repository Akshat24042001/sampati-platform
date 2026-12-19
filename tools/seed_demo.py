"""Seed the dev database with one demo site, one file camera, one zone and one rule (published version 1).

Safe to run again: it finds what exists and changes nothing. Every write is audited as `system:seed`.
Run migrations first. Usage: .venv/Scripts/python tools/seed_demo.py
"""

from __future__ import annotations

import asyncio
import logging
import sys
import uuid

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.core.config import get_settings
from backend.app.core.database import make_engine, make_session_factory
from backend.app.core.site_models import Site
from backend.app.modules.cameras import service as cameras
from backend.app.modules.logs import service as audit
from backend.app.modules.rules import service as rules
from backend.app.modules.zones import service as zones
from contracts.rules import Compare, RuleDef, Severity
from contracts.vision import Point, ZoneDef

logger = logging.getLogger("seed_demo")

ACTOR = "system:seed"
SITE_NAME = "Demo site"
CAMERA_NAME = "Demo camera"
CLIP_PATH = "tests/clips/people-walking.mp4"
# Fixed ids, so a second run finds the same zone and rule.
ZONE_KEY = uuid.uuid5(uuid.NAMESPACE_URL, "sampati:demo:zone")
RULE_KEY = uuid.uuid5(uuid.NAMESPACE_URL, "sampati:demo:rule")
FULL_VIEW = (Point(x=0, y=0), Point(x=1, y=0), Point(x=1, y=1), Point(x=0, y=1))
RULE_SECONDS = 30
RULE_COOLDOWN_SECONDS = 600


async def ensure_site(session: AsyncSession) -> Site:
    site = await session.scalar(select(Site).where(Site.name == SITE_NAME))
    if site is None:
        site = Site(name=SITE_NAME)
        session.add(site)
        await session.flush()
        await audit.record(
            session,
            action="site.create",
            entity_type="site",
            entity_id=str(site.id),
            actor_label=ACTOR,
            site_id=site.id,
            new_value={"name": SITE_NAME},
        )
    return site


async def publish_version_one(
    session: AsyncSession, site_id: uuid.UUID, camera_id: uuid.UUID, rule_seconds: int = RULE_SECONDS
) -> bool:
    """Make version 1 with the demo zone and rule. Returns False if version 1 already exists."""
    if await rules.get_version_by_number(session, site_id, 1) is not None:
        return False
    draft = await rules.create_draft(session, site_id, actor_label=ACTOR)
    zone = ZoneDef(
        zone_id=str(ZONE_KEY),
        name="Whole view",
        polygon=FULL_VIEW,
        camera_ids=(str(camera_id),),
        min_people=1,
    )
    await zones.add_zone(session, draft.id, zone, actor_label=ACTOR)
    rule = RuleDef(
        rule_id=str(RULE_KEY),
        version=draft.number,
        name="Nobody in the room",
        measure="people_in_zone",
        zone_ids=(str(ZONE_KEY),),
        compare=Compare.LT,
        value=1,
        for_seconds=rule_seconds,
        severity=Severity.MEDIUM,
        cooldown_seconds=RULE_COOLDOWN_SECONDS,
    )
    await rules.add_rule(session, draft.id, rule, actor_label=ACTOR)
    await rules.publish(session, draft.id, actor_label=ACTOR)
    return True


async def seed(
    database: str | None = None, clip_path: str = CLIP_PATH, rule_seconds: int = RULE_SECONDS
) -> dict[str, str]:
    """Seed the named database (tests, e2e) or the dev database. Clip and rule time can be set (D29)."""
    engine = make_engine(get_settings().database_url(database=database))
    factory = make_session_factory(engine)
    try:
        async with factory() as session:
            site = await ensure_site(session)
            camera = await cameras.get_by_name(session, site.id, CAMERA_NAME)
            if camera is None:
                camera = await cameras.create_file_camera(
                    session, site.id, CAMERA_NAME, clip_path, actor_label=ACTOR
                )
            created = await publish_version_one(session, site.id, camera.id, rule_seconds)
            await session.commit()
    finally:
        await engine.dispose()
    return {"site": str(site.id), "camera": str(camera.id), "version_1": "created" if created else "kept"}


def main() -> int:
    logging.basicConfig(level=logging.INFO, format="%(message)s", stream=sys.stdout)
    for name, value in asyncio.run(seed()).items():
        logger.info("%s: %s", name, value)
    return 0


if __name__ == "__main__":
    sys.exit(main())
