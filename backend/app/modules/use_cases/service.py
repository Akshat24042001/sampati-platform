"""The use case library and the check that a client only runs what was sold to them (D73)."""

from __future__ import annotations

import uuid
from collections.abc import Mapping, Sequence
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.core.errors import AppError, ConflictError, NotFoundError
from backend.app.modules.access.principal import Principal
from backend.app.modules.features import service as features
from backend.app.modules.features.catalog import SiteFeatures
from backend.app.modules.logs import service as audit
from backend.app.modules.rules import service as rules
from backend.app.modules.rules.schemas import PPE_MEASURE, ZONE_MEASURES, RuleIn, RuleOut
from backend.app.modules.use_cases import starter
from backend.app.modules.use_cases.models import UseCase
from backend.app.modules.use_cases.schemas import (
    ClientUseCase,
    RuleChoicesOut,
    UseCaseEdit,
    UseCaseIn,
    UseCaseOut,
)
from backend.app.modules.zones import service as zones
from contracts.features import Grant, may_run
from contracts.rules import RuleDef
from contracts.secret_store import SecretStoreError, decrypt_bytes, encrypt_bytes

REFUSED = 422
ENTITY = "use_case"
# "provider." keeps the entry out of the client's Changes page.
CREATED, CHANGED = "provider.use_case.create", "provider.use_case.update"
PICK_ONE = "Pick a use case for this rule."
NOT_GIVEN = "This use case is not part of your plan."
MEANING = "What this rule watches for cannot be changed. Add a new rule instead."
CAMERAS_FULL = "This use case is already on all the cameras in your plan."
KIT_OFF = "Switch on Safety kit too, or take away the use cases that need it."


async def library(session: AsyncSession) -> Sequence[UseCase]:
    """Every use case by name. The first look fills an empty library with the starters."""
    if not await session.scalar(select(func.count()).select_from(UseCase)):
        await session.execute(insert(UseCase).values(starter.rows()).on_conflict_do_nothing())
    return (await session.scalars(select(UseCase).order_by(func.lower(UseCase.name)))).all()


def _price(row: UseCase) -> int | None:
    try:
        return int(decrypt_bytes(row.price).decode()) if row.price else None
    except (SecretStoreError, ValueError):
        return None


def _shape(row: UseCase) -> dict[str, Any]:
    names = ("id", "name", "help", "measure", "compare", "value", "value_open")
    rest = ("for_seconds", "severity", "window", "permit")
    return {name: getattr(row, name) for name in (*names, *rest)}


async def cameras_used(session: AsyncSession, version_id: uuid.UUID) -> dict[str, set[uuid.UUID]]:
    """Use case id -> the cameras its switched-on rules watch in this version."""
    on_camera: dict[str, uuid.UUID] = {}
    for zone in await zones.list_for_version(session, version_id):
        ids = await zones.camera_ids(session, zone.id)
        if ids:
            on_camera[str(zone.zone_key)] = min(ids)  # the camera that counts for the zone
    used: dict[str, set[uuid.UUID]] = {}
    for row in await rules.list_rules(session, version_id):
        rule = rules.parse_rule(row)
        if rule.use_case_id is not None and rule.enabled:
            found = {on_camera[z] for z in rule.zone_ids if z in on_camera}
            used.setdefault(rule.use_case_id, set()).update(found)
    return used


async def _used_now(session: AsyncSession, site_id: uuid.UUID) -> dict[str, set[uuid.UUID]]:
    version = await rules.get_draft(session, site_id) or await rules.latest_published(session, site_id)
    return await cameras_used(session, version.id) if version else {}


async def for_provider(session: AsyncSession, site_id: uuid.UUID) -> list[UseCaseOut]:
    used = await _used_now(session, site_id)
    return [
        UseCaseOut(
            **_shape(row),
            packs=row.packs,
            retired=row.retired,
            price=_price(row),
            cameras_used=len(used.get(str(row.id), ())),
        )
        for row in await library(session)
    ]


async def _name_is_free(session: AsyncSession, name: str, but: uuid.UUID | None = None) -> None:
    query = select(UseCase.id).where(func.lower(UseCase.name) == name.lower())
    found = await session.scalar(query.where(UseCase.id != but) if but else query)
    if found is not None:
        raise ConflictError("There is already a use case with this name.")


def _apply(row: UseCase, body: UseCaseEdit) -> None:
    row.name, row.help = body.name.strip(), body.help.strip()
    row.for_seconds, row.severity, row.permit = body.for_seconds, body.severity.value, body.permit
    row.window = body.window.model_dump(mode="json") if body.window else None
    row.packs = list(dict.fromkeys(p.strip() for p in body.packs if p.strip()))
    row.retired = body.retired
    row.price = encrypt_bytes(str(body.price).encode()) if body.price is not None else None


async def _log(session: AsyncSession, who: Principal, action: str, row: UseCase) -> None:
    """The price is left out: the log is readable to anyone who can read the database."""
    await audit.record(
        session,
        action=action,
        entity_type=ENTITY,
        entity_id=str(row.id),
        actor_user_id=who.user_id,
        actor_label=who.username,
        new_value={**_shape(row), "id": str(row.id), "packs": row.packs, "retired": row.retired},
    )


async def create(session: AsyncSession, who: Principal, body: UseCaseIn) -> uuid.UUID:
    await library(session)  # so an own use case never keeps the starters away
    if body.measure not in ZONE_MEASURES:
        raise AppError("That measure is not known.", REFUSED)
    if body.value_open and body.value < 1:
        raise AppError("A number the client may change must start at 1 or more.", REFUSED)
    if body.compare.value == "eq" and body.value < 1:
        raise AppError('"Exactly" needs a number of 1 or more. For none, use "is less than 1".', REFUSED)
    if body.measure == PPE_MEASURE and (body.compare.value != "gt" or body.value != 0 or body.value_open):
        raise AppError('A safety kit use case is always "more than 0".', REFUSED)
    await _name_is_free(session, body.name.strip())
    row = UseCase(
        id=uuid.uuid4(),
        measure=body.measure,
        compare=body.compare.value,
        value=body.value,
        value_open=body.value_open,
    )
    _apply(row, body)
    session.add(row)
    await session.flush()
    await _log(session, who, CREATED, row)
    return row.id


async def update(session: AsyncSession, who: Principal, use_case_id: uuid.UUID, body: UseCaseEdit) -> None:
    row = await session.get(UseCase, use_case_id, with_for_update=True)
    if row is None:
        raise NotFoundError("That use case was not found.")
    await _name_is_free(session, body.name.strip(), use_case_id)
    _apply(row, body)
    await session.flush()
    await _log(session, who, CHANGED, row)


async def grants_for(
    session: AsyncSession, wanted: Mapping[uuid.UUID, int | None], levels: Mapping[str, str]
) -> dict[str, Grant]:
    """The ticked use cases as they go into the signed list, each with what it means."""
    known = {row.id: row for row in await library(session)}
    out: dict[str, Grant] = {}
    for key, cameras in wanted.items():
        row = known.get(key)
        if row is None:
            raise NotFoundError("That use case was not found.")
        if row.measure == PPE_MEASURE and levels.get("ppe") != "edit":
            raise AppError(KIT_OFF, REFUSED)
        out[str(key)] = Grant(row.measure, row.compare, None if row.value_open else row.value, cameras)
    return out


async def choices(session: AsyncSession, principal: Principal, site_id: uuid.UUID) -> RuleChoicesOut:
    """What a new rule can be made from. No price and nothing about use cases the client does not have."""
    given = (await features.current(session)).use_cases
    if given is None:
        return RuleChoicesOut(only_these=False, use_cases=[])
    used = await _used_now(session, site_id)
    kit = principal.is_provider or principal.features["ppe"] != "off"
    out: list[ClientUseCase] = []
    for row in await library(session):
        grant = given.get(str(row.id))
        if grant is None or (row.measure == PPE_MEASURE and not kit):
            continue
        count = len(used.get(str(row.id), ()))
        out.append(ClientUseCase(**_shape(row), cameras=grant.cameras, cameras_used=count))
    return RuleChoicesOut(only_these=not principal.is_provider, use_cases=out)


def _same_meaning(old: RuleDef, body: RuleIn) -> bool:
    """For a rule from before use cases: the number may move, but never to or from none."""
    same = old.measure == body.measure and old.compare == body.compare
    return same and (old.value == body.value or (old.value > 1 and body.value > 1))


async def check_rule(
    session: AsyncSession, principal: Principal, body: RuleIn, old: RuleDef | None = None
) -> None:
    """Stops a rule that was not sold. Aivaura may also make rules without a use case."""
    given = (await features.current(session)).use_cases
    wanted = str(body.use_case_id) if body.use_case_id else None
    if wanted is None:
        if given is None or principal.is_provider:
            return
        if old is None:
            raise AppError(PICK_ONE, REFUSED)
        if old.use_case_id is not None or not _same_meaning(old, body):
            raise AppError(MEANING, REFUSED)
        return
    grant = (given or {}).get(wanted)
    if grant is None:
        raise AppError(NOT_GIVEN, REFUSED)
    if not grant.fits(body.measure, body.compare.value, body.value):
        raise AppError(MEANING, REFUSED)


async def check_cameras(
    session: AsyncSession, before: Mapping[str, set[uuid.UUID]], version_id: uuid.UUID
) -> None:
    """After a change: no use case reaches a new camera above its number. What already runs is left alone."""
    given = (await features.current(session)).use_cases
    if given is None:
        return
    for key, now in (await cameras_used(session, version_id)).items():
        grant = given.get(key)
        full = grant is not None and grant.cameras is not None and len(now) > grant.cameras
        if full and not now <= before.get(key, set()):
            raise ConflictError(CAMERAS_FULL)


def runs(site: SiteFeatures, rule: RuleDef | RuleOut) -> bool:
    key = str(rule.use_case_id) if rule.use_case_id else None
    return may_run(site.use_cases, key, rule.measure, str(rule.compare), rule.value)


async def running_rules(session: AsyncSession, version_id: uuid.UUID) -> list[tuple[uuid.UUID, RuleDef]]:
    """The rules the camera program really runs: those of a use case that was taken away are left out."""
    site = await features.current(session)
    found = [(row.rule_key, rules.parse_rule(row)) for row in await rules.list_rules(session, version_id)]
    return [(key, rule) for key, rule in found if runs(site, rule)]
