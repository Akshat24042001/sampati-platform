"""Test helpers: a site, and incidents written the way `vision` writes them (its own database role)."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.engine import URL
from sqlalchemy.ext.asyncio import create_async_engine

from backend.app.core.config import get_settings
from backend.app.core.site_models import Site
from backend.tests.appclient import Env
from contracts.db.tables import incidents


def vision_url(database: str) -> URL:
    s = get_settings()
    return URL.create(
        "postgresql+asyncpg",
        username=s.vision_user,
        password=s.vision_password.get_secret_value(),
        host=s.db_host,
        port=s.db_port,
        database=database,
    )


async def site_id(env: Env) -> uuid.UUID:
    """The oldest site, made if missing."""
    async with env.factory() as session:
        found = await session.scalar(select(Site.id).order_by(Site.created_at, Site.id).limit(1))
        if found is None:
            session.add(Site(name="Test site"))
            await session.commit()
            found = await session.scalar(select(Site.id).limit(1))
        assert found is not None
        return found


def incident_values(site: uuid.UUID, **over: Any) -> dict[str, Any]:
    now = datetime.now(UTC)
    values: dict[str, Any] = {
        "id": uuid.uuid4(),
        "site_id": site,
        "rule_key": uuid.uuid4(),
        "rule_version": 1,
        "subject_id": uuid.uuid4(),
        "severity": "high",
        "opened_at": now,
        "condition_since": now,
        "measure": "people_in_zone",
        "compare": "lt",
        "threshold": 1.0,
        "value": 0.0,
        "model_name": "rfdetr-nano",
        "explanation": {"counts": [0, 0, 0]},
        "idempotency_key": f"test:{uuid.uuid4()}",
    }
    values.update(over)
    return values


async def insert_incident(database: str, values: dict[str, Any]) -> uuid.UUID | None:
    """Insert as the vision role with ON CONFLICT DO NOTHING on the key. None when the key existed."""
    engine = create_async_engine(vision_url(database))
    try:
        async with engine.begin() as conn:
            stmt = (
                insert(incidents).values(**values).on_conflict_do_nothing(index_elements=["idempotency_key"])
            )
            return (await conn.execute(stmt.returning(incidents.c.id))).scalar_one_or_none()
    finally:
        await engine.dispose()
