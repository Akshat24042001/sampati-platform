"""Copy the cameras in secrets/cameras.enc into the database as disabled RTSP cameras (P3-02).

Safe to run again: an existing camera is updated only where something differs. Logs names and counts,
never addresses, logins or passwords. Usage: .venv/Scripts/python -m tools.import_cameras_db
"""

from __future__ import annotations

import asyncio
import logging
import sys
from dataclasses import dataclass
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.core.config import get_settings
from backend.app.core.database import make_engine, make_session_factory
from backend.app.core.site_models import Site
from backend.app.modules.cameras import service as cameras
from contracts.secret_store import read_secrets
from tools.camera_store import CAMERAS_ENC, CAMERAS_JSON, CameraInfo, load_cameras

logger = logging.getLogger("import_cameras_db")
ACTOR = "system:import"


@dataclass(frozen=True, slots=True)
class Result:
    created: list[str]
    updated: list[str]
    unchanged: list[str]


async def import_into(
    session: AsyncSession, site_id: object, infos: list[CameraInfo], logins: dict[str, dict[str, str]]
) -> Result:
    created: list[str] = []
    updated: list[str] = []
    unchanged: list[str] = []
    for info in infos:
        login = logins[info.id]
        existing = await cameras.get_by_name(session, site_id, info.name)  # type: ignore[arg-type]
        if existing is None:
            await cameras.create_rtsp_camera(
                session,
                site_id,  # type: ignore[arg-type]
                info.name,
                host=info.host,
                port=info.port,
                main_path=info.main_path,
                sub_path=info.sub_path,
                username=login["username"],
                password=login["password"],
                enabled=False,
                actor_label=ACTOR,
            )
            created.append(info.name)
            continue
        changed = await cameras.update_stream(
            session,
            existing,
            host=info.host,
            port=info.port,
            main_path=info.main_path,
            sub_path=info.sub_path,
            actor_label=ACTOR,
        )
        user_same = existing.username == login["username"]
        if not user_same or not cameras.password_matches(existing, login["password"]):
            await cameras.update_login(
                session,
                existing.site_id,
                existing.id,
                username=None if user_same else login["username"],
                password=login["password"],
                actor_label=ACTOR,
            )
            changed = True
        (updated if changed else unchanged).append(info.name)
    return Result(created, updated, unchanged)


async def run(
    json_path: Path = CAMERAS_JSON, enc_path: Path = CAMERAS_ENC, database: str | None = None
) -> Result | None:
    infos = load_cameras(json_path)
    logins = read_secrets(enc_path)
    infos = [i for i in infos if i.id in logins]
    engine = make_engine(get_settings().database_url(database=database))
    try:
        factory = make_session_factory(engine)
        async with factory() as session:
            site = await session.scalar(select(Site).order_by(Site.created_at).limit(1))
            if site is None:
                logger.error("no site in the database yet; run tools/seed_demo.py first")
                return None
            result = await import_into(session, site.id, infos, logins)
            await session.commit()
            return result
    finally:
        await engine.dispose()


def main() -> int:
    logging.basicConfig(level=logging.INFO, format="%(message)s", stream=sys.stdout)
    result = asyncio.run(run())
    if result is None:
        return 1
    logger.info(
        "cameras: %d created, %d updated, %d unchanged",
        len(result.created),
        len(result.updated),
        len(result.unchanged),
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
