"""Login dependencies. `require_permission` is the API-side check that hiding a button is not."""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from typing import Annotated

from fastapi import Depends, Request, status
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.core.deps import db_session
from backend.app.core.errors import AppError
from backend.app.modules.access import service
from backend.app.modules.access.service import AuthError, Principal

__all__ = ["Principal", "current_principal", "require_permission"]

FORBIDDEN_MESSAGE = "You do not have permission to do this."
BEARER_PREFIX = "bearer "


async def current_principal(
    request: Request, session: Annotated[AsyncSession, Depends(db_session, scope="function")]
) -> Principal:
    header = request.headers.get("authorization", "")
    if not header.lower().startswith(BEARER_PREFIX):
        raise AuthError(service.SESSION_ENDED_MESSAGE)
    return await service.authenticate(session, header[len(BEARER_PREFIX) :].strip())


def require_permission(permission: str) -> Callable[[Principal], Awaitable[Principal]]:
    async def check(principal: Annotated[Principal, Depends(current_principal)]) -> Principal:
        if permission not in principal.permissions:
            raise AppError(FORBIDDEN_MESSAGE, status.HTTP_403_FORBIDDEN)
        return principal

    return check
