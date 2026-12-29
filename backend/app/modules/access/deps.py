"""Login dependencies. `require_permission` is the API-side check that hiding a button is not."""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from typing import Annotated

from fastapi import Depends, Request, status
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.core.deps import db_session
from backend.app.core.errors import NOT_FOUND_MESSAGE, AppError, NotFoundError
from backend.app.modules.access import service
from backend.app.modules.access.principal import Principal
from backend.app.modules.access.service import AuthError

__all__ = ["Principal", "current_principal", "need", "require_permission"]

FORBIDDEN_MESSAGE = "You do not have permission to do this."
BEARER_PREFIX = "bearer "


async def current_principal(
    request: Request, session: Annotated[AsyncSession, Depends(db_session, scope="function")]
) -> Principal:
    header = request.headers.get("authorization", "")
    if not header.lower().startswith(BEARER_PREFIX):
        raise AuthError(service.SESSION_ENDED_MESSAGE)
    return await service.authenticate(session, header[len(BEARER_PREFIX) :].strip())


def need(principal: Principal, *permissions: str) -> None:
    """Any one of these is enough. Off for the site or the person means gone, not "not allowed"."""
    if any(name in principal.permissions for name in permissions):
        return
    if any(name in principal.withheld for name in permissions):
        raise NotFoundError(NOT_FOUND_MESSAGE)
    raise AppError(FORBIDDEN_MESSAGE, status.HTTP_403_FORBIDDEN)


def require_permission(*permissions: str) -> Callable[[Principal], Awaitable[Principal]]:
    async def check(principal: Annotated[Principal, Depends(current_principal)]) -> Principal:
        need(principal, *permissions)
        return principal

    return check
