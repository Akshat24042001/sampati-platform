"""A camera with one published zone and rule, and an Admin login, for version and rule tests."""

from __future__ import annotations

import uuid

from backend.app.modules.access.permissions import ADMIN
from backend.app.modules.cameras import service as cameras
from backend.app.modules.rules import service as rules
from backend.app.modules.zones import service as zones
from backend.tests.appclient import Env
from backend.tests.incident_helpers import site_id
from contracts.rules import Compare, RuleDef, Severity
from contracts.vision import Point, ZoneDef

SQUARE = [{"x": 0.1, "y": 0.1}, {"x": 0.9, "y": 0.1}, {"x": 0.9, "y": 0.9}, {"x": 0.1, "y": 0.9}]
ZONE_KEY = uuid.uuid4()
RULE_KEY = uuid.uuid4()


async def setup_published(env: Env) -> tuple[uuid.UUID, dict[str, str]]:
    site = await site_id(env)
    async with env.factory() as session:
        camera = await cameras.create_file_camera(
            session, site, f"cam-{uuid.uuid4().hex[:6]}", "clip.mp4", actor_label="test"
        )
        version = await rules.create_draft(session, site, actor_label="test")
        zone = ZoneDef(
            zone_id=str(ZONE_KEY),
            name="Boiler",
            polygon=tuple(Point(**p) for p in SQUARE),
            camera_ids=(str(camera.id),),
            min_people=1,
        )
        await zones.add_zone(session, version.id, zone, actor_label="test")
        rule = RuleDef(
            rule_id=str(RULE_KEY),
            version=version.number,
            name="Boiler staffed",
            measure="people_in_zone",
            zone_ids=(str(ZONE_KEY),),
            compare=Compare.LT,
            value=1,
            for_seconds=180,
            severity=Severity.HIGH,
            cooldown_seconds=600,
        )
        await rules.add_rule(session, version.id, rule, actor_label="test")
        await rules.publish(session, version.id, actor_label="test")
        await session.commit()
        camera_id = camera.id
    _, token = await env.login(await env.make_user(ADMIN))
    return camera_id, {"authorization": f"Bearer {token}"}
