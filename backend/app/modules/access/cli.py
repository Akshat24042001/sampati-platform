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


async def has_people() -> bool:
    engine = make_engine()
    try:
        async with make_session_factory(engine)() as session:
            return await service.any_user(session)
    finally:
        await engine.dispose()


def first_owner() -> int:
    """Ask for the first Owner in this window. Does nothing when someone can already sign in."""
    if asyncio.run(has_people()):
        return 0
    if not sys.stdin.isatty():
        logger.info(
            "No login yet. In a normal window run: "
            "python -m backend.app.modules.access.cli create-owner --username NAME"
        )
        return 0
    logger.info("No login yet. Make your Owner login now. The password is not shown while you type.")
    while True:
        username = input("Username: ").strip()
        password = getpass.getpass("Password: ")
        if password != getpass.getpass("Repeat password: "):
            logger.info("The passwords do not match. Try again.")
            continue
        try:
            asyncio.run(create_owner(username, password))
        except AppError as exc:
            logger.info("%s Try again.", exc.message)
            continue
        logger.info("Owner %s created.", username.lower())
        return 0


def main(argv: list[str] | None = None) -> int:
    logging.basicConfig(level=logging.INFO, format="%(message)s", stream=sys.stdout)
    parser = argparse.ArgumentParser(prog="access.cli")
    sub = parser.add_subparsers(dest="command", required=True)
    owner = sub.add_parser("create-owner", help="create a user with the Owner role")
    owner.add_argument("--username", required=True)
    sub.add_parser("first-owner", help="ask for the first Owner, only when there is no login yet")
    args = parser.parse_args(argv)
    if args.command == "first-owner":
        return first_owner()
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
