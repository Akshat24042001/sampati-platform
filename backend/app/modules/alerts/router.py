"""Alert apps: which are set up and switched on, and a test message. The switches are settings."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends
from fastapi.responses import JSONResponse
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.core.deps import db_session
from backend.app.core.errors import NOT_FOUND_MESSAGE, NotFoundError
from backend.app.core.responses import Envelope, ok
from backend.app.modules.access.deps import Principal, require_permission
from backend.app.modules.access.permissions import SETTINGS_EDIT, SETTINGS_VIEW
from backend.app.modules.alerts import channels
from backend.app.modules.alerts.config import APPS, load
from backend.app.modules.alerts.schemas import AlertAppOut
from backend.app.modules.features import accounts
from backend.app.modules.settings import service as settings_service
from backend.app.modules.settings.schemas import EmptyOut
from backend.app.modules.settings.service import Actor

router = APIRouter(prefix="/alert-apps", tags=["alerts"])

View = Annotated[Principal, Depends(require_permission(SETTINGS_VIEW))]
Edit = Annotated[Principal, Depends(require_permission(SETTINGS_EDIT))]
Db = Annotated[AsyncSession, Depends(db_session, scope="function")]


@router.get("", response_model=Envelope[list[AlertAppOut]])
async def list_apps(principal: View, session: Db) -> JSONResponse:
    config = await load(session, await settings_service.require_site(session))
    settings = await accounts.settings_now(session)
    return ok(
        [
            AlertAppOut(app=app, enabled=app in config.enabled, ready=not channels.missing(app, settings))
            for app in APPS
            if principal.features[app] != "off"
        ]
    )


@router.post("/{app}/test", response_model=Envelope[EmptyOut])
async def send_test(app: str, principal: Edit, session: Db) -> JSONResponse:
    if principal.features.get(app) == "off":
        raise NotFoundError(NOT_FOUND_MESSAGE)
    actor = Actor(principal.user_id, principal.username, principal.is_owner)
    await channels.send_test(session, actor, app)
    return ok({})
