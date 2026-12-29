"""Make or reset Aivaura's login on this PC. Everything secret is typed here and never taken as an argument.

Run: python -m backend.app.modules.provider.cli create --username NAME
     python -m backend.app.modules.provider.cli reset
"""

from __future__ import annotations

import argparse
import asyncio
import getpass
import logging
import sys
from collections.abc import Awaitable, Callable

from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.core.database import make_engine, make_session_factory
from backend.app.core.errors import AppError
from backend.app.modules.cameras import service as cameras
from backend.app.modules.provider import service, totp

logger = logging.getLogger("provider.cli")


async def _in_session[T](work: Callable[[AsyncSession], Awaitable[T]]) -> T:
    engine = make_engine()
    try:
        async with make_session_factory(engine)() as session:
            found = await work(session)
            await session.commit()
            return found
    finally:
        await engine.dispose()


def _ask_password() -> str | None:
    logger.info("Use a password that is different for every client. It is not shown while you type.")
    password = getpass.getpass("New password: ")
    if password != getpass.getpass("Repeat password: "):
        logger.error("The passwords do not match.")
        return None
    return password


def _show(secret: str, recovery: str, username: str) -> None:
    """Printed to this window only, never to the log file."""
    lines = (
        "",
        "In your authenticator app choose to add an account by typing a key, then enter:",
        f"  Account: Sampati {username}",
        f"  Key:     {secret}",
        f"  Or open: {totp.app_link(secret, username)}",
        "",
        f"Recovery code, works once: {recovery}",
        "Keep it on paper or in a password manager, not on this PC. Neither is shown again.",
        "Sign in at the address of this app followed by /aivaura/",
        "",
    )
    sys.stdout.write("\n".join(lines) + "\n")


def _create(username: str) -> None:
    password = _ask_password()
    if password is None:
        return

    async def work(session: AsyncSession) -> tuple[str, str]:
        in_use = await cameras.count(session) > 0
        return await service.set_up(session, username, password, keep_all=in_use)

    secret, recovery = asyncio.run(_in_session(work))
    _show(secret, recovery, username.strip().lower())


def _reset() -> None:
    recovery = getpass.getpass("Recovery code: ")
    password = _ask_password()
    if password is None:
        return

    async def work(session: AsyncSession) -> tuple[str, str, str]:
        return await service.reset(session, recovery, password)

    _show(*asyncio.run(_in_session(work)))


def main(argv: list[str] | None = None) -> int:
    logging.basicConfig(level=logging.INFO, format="%(message)s", stream=sys.stdout)
    parser = argparse.ArgumentParser(prog="provider.cli")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("create", help="make the Aivaura login").add_argument("--username", required=True)
    sub.add_parser("reset", help="new password and codes, with the recovery code")
    args = parser.parse_args(argv)
    try:
        if args.command == "create":
            _create(args.username)
        else:
            _reset()
    except AppError as exc:
        logger.error("%s", exc.message)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
