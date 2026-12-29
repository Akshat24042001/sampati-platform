from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Request, Response
from fastapi.responses import JSONResponse
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.core.deps import db_session
from backend.app.core.responses import Envelope, ok
from backend.app.modules.access import service
from backend.app.modules.access.deps import current_principal
from backend.app.modules.access.principal import Principal
from backend.app.modules.access.schemas import EmptyOut, LoginIn, TokenOut, UserOut
from backend.app.modules.access.service import LoginResult

AUTH_PREFIX = "/auth"
COOKIE_NAME = "sampati_refresh"
COOKIE_PATH = "/api/v1/auth"

router = APIRouter(prefix=AUTH_PREFIX, tags=["auth"])


def _user_out(p: Principal) -> UserOut:
    return UserOut(
        id=p.user_id,
        username=p.username,
        role=p.role,
        permissions=sorted(p.permissions),
        features=dict(p.features),
        technical=p.technical,
        hidden_tabs=sorted(p.hidden_tabs),
    )


def token_reply(result: LoginResult) -> JSONResponse:
    body = TokenOut(
        access_token=result.access_token,
        expires_in=result.access_seconds,
        user=_user_out(result.principal),
    )
    response = ok(body)
    response.set_cookie(
        COOKIE_NAME,
        result.refresh_token,
        max_age=result.refresh_seconds,
        path=COOKIE_PATH,
        httponly=True,
        secure=True,
        samesite="strict",
    )
    return response


def _ip(request: Request) -> str | None:
    return request.client.host if request.client else None


@router.post("/login", response_model=Envelope[TokenOut])
async def login(
    body: LoginIn, request: Request, session: Annotated[AsyncSession, Depends(db_session, scope="function")]
) -> JSONResponse:
    result = await service.login(session, body.username, body.password, _ip(request))
    return token_reply(result)


@router.post("/refresh", response_model=Envelope[TokenOut])
async def refresh(
    request: Request, session: Annotated[AsyncSession, Depends(db_session, scope="function")]
) -> JSONResponse:
    result = await service.refresh(session, request.cookies.get(COOKIE_NAME), _ip(request))
    return token_reply(result)


@router.post("/logout", response_model=Envelope[EmptyOut])
async def logout(
    request: Request, session: Annotated[AsyncSession, Depends(db_session, scope="function")]
) -> JSONResponse:
    await service.logout(session, request.cookies.get(COOKIE_NAME), _ip(request))
    response = ok({})
    response.delete_cookie(COOKIE_NAME, path=COOKIE_PATH, httponly=True, secure=True, samesite="strict")
    return response


@router.get("/me", response_model=Envelope[UserOut])
async def me(principal: Annotated[Principal, Depends(current_principal)]) -> Response:
    return ok(_user_out(principal))
