"""Prepare the database for the browser test (D29). Never prints the password.

Makes a fresh database `sampati_e2e` on the dev server, migrates it, seeds a camera that plays the e2e
clip and the rule people_in_zone < 1 for 20 s, creates an Owner (login written to git-ignored
`local/e2e.json`), plays the clip once and checks that one incident exists.
Usage: .venv/Scripts/python -m tools.e2e_setup
"""

from __future__ import annotations

import asyncio
import json
import logging
import os
import secrets
import subprocess
import sys

from alembic import command
from alembic.config import Config
from sqlalchemy import func, select, text
from sqlalchemy.engine import Connection
from sqlalchemy.ext.asyncio import create_async_engine

from backend.app.core.config import ROOT_DIR, get_settings
from backend.app.core.database import make_engine, make_session_factory
from backend.app.modules.access import service as access
from backend.app.modules.access.permissions import OWNER
from backend.app.modules.incidents.models import Incident
from tools import make_e2e_clip
from tools.seed_demo import seed

logger = logging.getLogger("e2e_setup")

DATABASE = "sampati_e2e"
LOGIN_FILE = ROOT_DIR / "local" / "e2e.json"
USERNAME = "e2e-owner"
RULE_SECONDS = 20
ACTOR = "system:e2e"
PASSWORD_BYTES = 18
VISION_TIMEOUT_S = 600


async def _admin(sql: str) -> None:
    engine = create_async_engine(
        get_settings().database_url(owner=True, database="postgres"),
        isolation_level="AUTOCOMMIT",
        connect_args={"timeout": 5},
    )
    try:
        async with engine.connect() as conn:
            await conn.execute(text(sql))
    finally:
        await engine.dispose()


def _upgrade(connection: Connection) -> None:
    cfg = Config(str(ROOT_DIR / "backend" / "alembic.ini"))
    cfg.set_main_option("script_location", str(ROOT_DIR / "backend" / "alembic"))
    cfg.attributes["connection"] = connection
    command.upgrade(cfg, "head")


async def fresh_database() -> None:
    await _admin(f'DROP DATABASE IF EXISTS "{DATABASE}" WITH (FORCE)')
    await _admin(f'CREATE DATABASE "{DATABASE}"')
    engine = create_async_engine(get_settings().database_url(owner=True, database=DATABASE))
    try:
        async with engine.begin() as conn:
            await conn.run_sync(_upgrade)
    finally:
        await engine.dispose()


async def create_owner(password: str) -> None:
    engine = make_engine(get_settings().database_url(database=DATABASE))
    try:
        async with make_session_factory(engine)() as session:
            await access.create_user(session, USERNAME, password, OWNER, actor_label=ACTOR)
            await session.commit()
    finally:
        await engine.dispose()


async def count_incidents() -> int:
    engine = make_engine(get_settings().database_url(database=DATABASE))
    try:
        async with make_session_factory(engine)() as session:
            return int(await session.scalar(select(func.count()).select_from(Incident)) or 0)
    finally:
        await engine.dispose()


def play_clip() -> int:
    env = {**os.environ, "SAMPATI_DB_NAME": DATABASE}
    done = subprocess.run(
        [sys.executable, "-m", "vision.service", "--once-file"],
        cwd=ROOT_DIR,
        env=env,
        timeout=VISION_TIMEOUT_S,
        capture_output=True,
        text=True,
        check=False,
    )
    if done.returncode != 0:
        logger.error("vision service failed:\n%s", done.stdout[-2000:] + done.stderr[-2000:])
    return done.returncode


async def run() -> int:
    if not make_e2e_clip.TARGET.is_file():
        if not make_e2e_clip.SOURCE.is_file():
            logger.error("%s", make_e2e_clip.missing_source_message())
            return 1
        make_e2e_clip.cut()
    if not (ROOT_DIR / "frontend" / "out" / "index.html").is_file():
        logger.error("The UI is not built. Run: pnpm -C frontend build")
        return 1
    await fresh_database()
    setup_logging()  # alembic resets logging
    clip = make_e2e_clip.TARGET.relative_to(ROOT_DIR).as_posix()
    await seed(database=DATABASE, clip_path=clip, rule_seconds=RULE_SECONDS)
    password = secrets.token_urlsafe(PASSWORD_BYTES)
    await create_owner(password)
    LOGIN_FILE.parent.mkdir(parents=True, exist_ok=True)
    LOGIN_FILE.write_text(json.dumps({"username": USERNAME, "password": password}), encoding="utf-8")
    if await asyncio.to_thread(play_clip) != 0:
        return 1
    found = await count_incidents()
    if found != 1:
        logger.error("expected 1 incident after the clip, found %d", found)
        return 1
    logger.info("e2e database ready: 1 incident, login in local/e2e.json")
    return 0


def setup_logging() -> None:
    logging.basicConfig(level=logging.INFO, format="%(message)s", stream=sys.stdout, force=True)


def main() -> int:
    setup_logging()
    return asyncio.run(run())


if __name__ == "__main__":
    sys.exit(main())
