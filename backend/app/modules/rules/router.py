"""GET /api/v1/rules: the rules of the published version, read only (so screens know each rule's seconds)."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends
from fastapi.responses import JSONResponse
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.core.deps import db_session
from backend.app.core.responses import Envelope, ok
from backend.app.modules.access.deps import Principal, require_permission
from backend.app.modules.access.permissions import INCIDENTS_VIEW
from backend.app.modules.rules import service
from backend.app.modules.rules.schemas import RuleOut
from backend.app.modules.settings import service as settings_service
from contracts.rules import RuleDef

router = APIRouter(prefix="/rules", tags=["rules"])

View = Annotated[Principal, Depends(require_permission(INCIDENTS_VIEW))]
Db = Annotated[AsyncSession, Depends(db_session)]


@router.get("", response_model=Envelope[list[RuleOut]])
async def list_rules(_: View, session: Db) -> JSONResponse:
    site_id = await settings_service.require_site(session)
    version = await service.latest_published(session, site_id)
    if version is None:
        return ok([])
    out: list[RuleOut] = []
    for rule in await service.list_rules(session, version.id):
        d = RuleDef.model_validate(rule.body)
        out.append(
            RuleOut(
                rule_key=rule.rule_key,
                name=rule.name,
                measure=d.measure,
                zone_ids=list(d.zone_ids),
                compare=d.compare.value,
                value=d.value,
                for_seconds=d.for_seconds,
                severity=d.severity.value,
            )
        )
    return ok(out)
