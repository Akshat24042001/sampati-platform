"""Aivaura's own page (D68). To anyone else every address here answers "Not found."."""

from __future__ import annotations

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Request, status
from fastapi.responses import JSONResponse
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.core.deps import db_session
from backend.app.core.errors import NOT_FOUND_MESSAGE, NotFoundError
from backend.app.core.responses import Envelope, ok
from backend.app.core.security import utcnow
from backend.app.modules.access import users_service
from backend.app.modules.access.deps import Principal, current_principal
from backend.app.modules.access.permissions import PROVIDER_MANAGE
from backend.app.modules.access.router import token_reply
from backend.app.modules.access.schemas import EmptyOut, TokenOut
from backend.app.modules.access.service import AuthError
from backend.app.modules.ai_look import service as ai_look
from backend.app.modules.cameras import service as cameras
from backend.app.modules.features import accounts, catalog
from backend.app.modules.features import service as features
from backend.app.modules.features.catalog import Limits
from backend.app.modules.provider import service, totp
from backend.app.modules.provider.schemas import (
    AiUseOut,
    CodesOut,
    CreatedOut,
    FeatureOut,
    FeaturesIn,
    LimitsIO,
    PasswordChangeIn,
    PasswordIn,
    ProviderLoginIn,
    ProviderStateOut,
    SecretIn,
    SecretOut,
)
from backend.app.modules.settings import service as settings_service
from backend.app.modules.use_cases import service as use_cases
from backend.app.modules.use_cases.schemas import UseCaseEdit, UseCaseIn, UseCaseOut

router = APIRouter(prefix="/provider", tags=["provider"])
Db = Annotated[AsyncSession, Depends(db_session, scope="function")]


async def provider_only(request: Request, session: Db) -> Principal:
    try:
        principal = await current_principal(request, session)
    except AuthError as exc:
        raise NotFoundError(NOT_FOUND_MESSAGE) from exc
    if PROVIDER_MANAGE not in principal.permissions:
        raise NotFoundError(NOT_FOUND_MESSAGE)
    return principal


Aivaura = Annotated[Principal, Depends(provider_only)]


@router.post("/login", response_model=Envelope[TokenOut])
async def login(body: ProviderLoginIn, request: Request, session: Db) -> JSONResponse:
    if await features.account(session) is None:
        raise NotFoundError(NOT_FOUND_MESSAGE)
    ip = request.client.host if request.client else None
    return token_reply(await service.login(session, body.username, body.password, body.code, ip))


async def _secrets(session: AsyncSession) -> list[SecretOut]:
    rows = await accounts.rows(session)
    return [
        SecretOut(name=n, is_set=True, hint=rows[n].hint, updated_at=rows[n].updated_at)
        if n in rows
        else SecretOut(name=n, is_set=False, hint="", updated_at=None)
        for n in accounts.NAMES
    ]


@router.get("/state", response_model=Envelope[ProviderStateOut])
async def state(_: Aivaura, session: Db) -> JSONResponse:
    site = await features.granted(session)
    return ok(
        ProviderStateOut(
            plan=site.plan,
            number=site.number,
            features=[
                FeatureOut(name=n, levels=list(levels), level=site.levels[n])
                for n, levels in catalog.FEATURES.items()
            ],
            plans={name: dict(levels) for name, levels in catalog.PLANS.items()},
            limits=LimitsIO(
                cameras=site.limits.cameras, users=site.limits.users, end_date=site.limits.end_date
            ),
            cameras_used=await cameras.count(session),
            users_used=await users_service.active_count(session),
            secrets=await _secrets(session),
            use_cases=None
            if site.use_cases is None
            else {uuid.UUID(key): grant.cameras for key, grant in site.use_cases.items()},
            tabs=list(catalog.TABS),
            hidden_tabs=sorted(site.hidden_tabs),
        )
    )


@router.get("/ai-use", response_model=Envelope[AiUseOut])
async def ai_use(_: Aivaura, session: Db) -> JSONResponse:
    """What the AI second look was asked in the last 30 days, and about what it cost."""
    used = await ai_look.use(session, utcnow())
    return ok(AiUseOut(questions=used.questions, unanswered=used.unanswered, rupees=used.rupees))


@router.put("/features", response_model=Envelope[EmptyOut])
async def save_features(body: FeaturesIn, who: Aivaura, session: Db) -> JSONResponse:
    limits = Limits(body.limits.cameras, body.limits.users, body.limits.end_date)
    await service.save_features(
        session, who, body.password, body.plan, body.levels, limits, body.use_cases, body.hidden_tabs
    )
    return ok({})


@router.get("/use-cases", response_model=Envelope[list[UseCaseOut]])
async def list_use_cases(_: Aivaura, session: Db) -> JSONResponse:
    return ok(await use_cases.for_provider(session, await settings_service.require_site(session)))


@router.post("/use-cases", response_model=Envelope[CreatedOut], status_code=status.HTTP_201_CREATED)
async def add_use_case(body: UseCaseIn, who: Aivaura, session: Db) -> JSONResponse:
    return ok(CreatedOut(id=await use_cases.create(session, who, body)), status.HTTP_201_CREATED)


@router.put("/use-cases/{use_case_id}", response_model=Envelope[EmptyOut])
async def change_use_case(
    use_case_id: uuid.UUID, body: UseCaseEdit, who: Aivaura, session: Db
) -> JSONResponse:
    await use_cases.update(session, who, use_case_id, body)
    return ok({})


@router.put("/accounts/{name}", response_model=Envelope[EmptyOut])
async def put_account(name: str, body: SecretIn, who: Aivaura, session: Db) -> JSONResponse:
    await service.put_secret(session, who, name, body.value)
    return ok({})


@router.post("/codes", response_model=Envelope[CodesOut])
async def new_codes(body: PasswordIn, who: Aivaura, session: Db) -> JSONResponse:
    secret, recovery, username = await service.new_codes(session, who, body.password)
    return ok(CodesOut(secret=secret, link=totp.app_link(secret, username), recovery_code=recovery))


@router.post("/password", response_model=Envelope[EmptyOut])
async def change_password(body: PasswordChangeIn, who: Aivaura, session: Db) -> JSONResponse:
    await service.change_password(session, who, body.password, body.new_password)
    return ok({})
