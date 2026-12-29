"""People routes (A-08). All need `users.manage`. No reply holds a password or its hash."""

from __future__ import annotations

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, status
from fastapi.responses import JSONResponse
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.core.deps import db_session
from backend.app.core.responses import Envelope, ok
from backend.app.modules.access import person_access, users_service
from backend.app.modules.access.deps import Principal, require_permission
from backend.app.modules.access.models import User
from backend.app.modules.access.permissions import USERS_MANAGE
from backend.app.modules.access.schemas import (
    AccessChoicesOut,
    EmptyOut,
    PasswordReset,
    UserAdd,
    UserChange,
    UserRow,
)

router = APIRouter(prefix="/users", tags=["users"])

Manage = Annotated[Principal, Depends(require_permission(USERS_MANAGE))]
ACCESS_FIELDS = {"features", "camera_ids"}
Db = Annotated[AsyncSession, Depends(db_session, scope="function")]


def _row(user: User) -> UserRow:
    return UserRow(
        id=user.id,
        username=user.username,
        role=user.role.name,
        is_active=user.is_active,
        last_login_at=user.last_login_at,
        features=user.features,
        camera_ids=None if user.camera_ids is None else [uuid.UUID(c) for c in user.camera_ids],
    )


@router.get("", response_model=Envelope[list[UserRow]])
async def list_users(_: Manage, session: Db) -> JSONResponse:
    return ok([_row(u) for u in await users_service.list_users(session)])


@router.get("/choices", response_model=Envelope[AccessChoicesOut])
async def access_choices(_: Manage, session: Db) -> JSONResponse:
    return ok(await person_access.choices(session))


@router.post("", response_model=Envelope[UserRow], status_code=status.HTTP_201_CREATED)
async def add_user(body: UserAdd, principal: Manage, session: Db) -> JSONResponse:
    user = await users_service.add_user(session, principal, body.username, body.password, body.role)
    await person_access.set_access(session, principal, user, body.model_dump(include=ACCESS_FIELDS))
    return ok(_row(user), status.HTTP_201_CREATED)


@router.patch("/{user_id}", response_model=Envelope[UserRow])
async def change_user(user_id: uuid.UUID, body: UserChange, principal: Manage, session: Db) -> JSONResponse:
    user = await users_service.change_user(
        session, principal, user_id, role=body.role, is_active=body.is_active
    )
    given = body.model_dump(include=ACCESS_FIELDS & body.model_fields_set)
    await person_access.set_access(session, principal, user, given)
    return ok(_row(user))


@router.post("/{user_id}/reset-password", response_model=Envelope[EmptyOut])
async def reset_password(
    user_id: uuid.UUID, body: PasswordReset, principal: Manage, session: Db
) -> JSONResponse:
    await users_service.reset_password(session, principal, user_id, body.password)
    return ok({})
