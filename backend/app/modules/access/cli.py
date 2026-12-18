"""Create the first Owner. The password is asked for with getpass, never taken as an argument.

Run: python -m backend.app.modules.access.cli create-owner --username NAME
"""

from __future__ import annotations

import argparse
import asyncio
import getpass
import logging
import sys

from backend.app.core.database import make_engine, make_session_factory
from backend.app.core.errors import AppError
from backend.app.modules.access import service
from backend.app.modules.access.permissions import OWNER

logger = logging.getLogger("access.cli")
CLI_ACTOR = "cli"


async def create_owner(username: str, password: str) -> None:
    engine = make_engine()
    try:
        async with make_session_factory(engine)() as session:
            await service.create_user(session, username, password, OWNER, actor_label=CLI_ACTOR)
            await session.commit()
    finally:
        await engine.dispose()


def main(argv: list[str] | None = None) -> int:
    logging.basicConfig(level=logging.INFO, format="%(message)s", stream=sys.stdout)
    parser = argparse.ArgumentParser(prog="access.cli")
    sub = parser.add_subparsers(dest="command", required=True)
    owner = sub.add_parser("create-owner", help="create a user with the Owner role")
    owner.add_argument("--username", required=True)
    args = parser.parse_args(argv)
    password = getpass.getpass("Password: ")
    if password != getpass.getpass("Repeat password: "):
        logger.error("The passwords do not match.")
        return 1
    try:
        asyncio.run(create_owner(args.username, password))
    except AppError as exc:
        logger.error("%s", exc.message)
        return 1
    logger.info("Owner %s created.", args.username.strip().lower())
    return 0


if __name__ == "__main__":
    sys.exit(main())
