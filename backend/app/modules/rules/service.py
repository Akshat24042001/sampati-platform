"""Versions (draft or published) and the rules inside them (blueprint 4.3, 4.4).

Rules are edited in the draft only. The versions module publishes, undoes and discards.
"""

from __future__ import annotations

import uuid
from collections.abc import Sequence
from typing import Any

from pydantic import ValidationError
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.core import registry
from backend.app.core.errors import AppError, ConflictError, NotFoundError
from backend.app.core.security import utcnow
from backend.app.modules.cameras import service as cameras
from backend.app.modules.logs import service as audit
from backend.app.modules.ppe import service as ppe
from backend.app.modules.rules import repository
from backend.app.modules.rules.models import DRAFT, PUBLISHED, ConfigVersion, Rule
from backend.app.modules.rules.schemas import (
    CAMERA_MEASURE,
    MEASURES,
    PPE_MEASURE,
    STILL_MEASURE,
    ZONE_MEASURES,
    RuleIn,
    RuleOut,
)
from contracts.rules import Compare, RuleDef

VERSION_ENTITY = "config_version"
REFUSED = 422
RULE_ENTITY = "rule"


async def latest_published(session: AsyncSession, site_id: uuid.UUID) -> ConfigVersion | None:
    return await repository.latest_published(session, site_id)


async def get_draft(session: AsyncSession, site_id: uuid.UUID) -> ConfigVersion | None:
    return await repository.get_draft(session, site_id)


async def rule_exists(session: AsyncSession, site_id: uuid.UUID, rule_key: uuid.UUID) -> bool:
    return await repository.rule_key_exists(session, site_id, rule_key)


async def get_version_by_number(
    session: AsyncSession, site_id: uuid.UUID, number: int
) -> ConfigVersion | None:
    return await repository.get_version_by_number(session, site_id, number)


async def list_rules(session: AsyncSession, version_id: uuid.UUID) -> Sequence[Rule]:
    return await repository.list_rules(session, version_id)


async def create_draft(
    session: AsyncSession, site_id: uuid.UUID, *, actor_label: str, actor_user_id: uuid.UUID | None = None
) -> ConfigVersion:
    if await repository.get_draft(session, site_id) is not None:
        raise ConflictError("There is already a draft. Publish it or drop it first.")
    number = await repository.latest_number(session, site_id) + 1
    version = ConfigVersion(site_id=site_id, number=number, status=DRAFT, created_by=actor_label)
    try:
        await repository.add_version(session, version)
    except IntegrityError as exc:
        raise ConflictError("Someone else just made a new version. Try again.") from exc
    await audit.record(
        session,
        action="version.create",
        entity_type=VERSION_ENTITY,
        entity_id=str(version.id),
        actor_user_id=actor_user_id,
        actor_label=actor_label,
        site_id=site_id,
        new_value={"number": number},
    )
    return version


async def copy_rules(session: AsyncSession, source: ConfigVersion, target: ConfigVersion) -> int:
    """Copy the rules of one version into another. Zone links are zone keys, so they carry over."""
    copied = 0
    for old in await repository.list_rules(session, source.id):
        body = {**old.body, "version": target.number}
        row = Rule(
            site_id=target.site_id,
            config_version_id=target.id,
            rule_key=old.rule_key,
            name=old.name,
            body=body,
        )
        await repository.add_rule(session, row)
        copied += 1
    return copied


async def require_draft(session: AsyncSession, version_id: uuid.UUID) -> ConfigVersion:
    """The version if it can still be changed. A published version never can."""
    version = await repository.get_version(session, version_id)
    if version is None:
        raise NotFoundError("That version was not found.")
    if version.status == PUBLISHED:
        raise ConflictError(f"Version {version.number} is published and cannot be changed.")
    return version


async def add_rule(
    session: AsyncSession,
    version_id: uuid.UUID,
    rule: RuleDef,
    *,
    actor_label: str,
    actor_user_id: uuid.UUID | None = None,
) -> Rule:
    version = await require_draft(session, version_id)
    try:
        rule_key = uuid.UUID(rule.rule_id)
    except ValueError as exc:
        raise AppError("A rule id must be a UUID.") from exc
    if rule.version != version.number:
        raise AppError(f"The rule says version {rule.version} but this draft is version {version.number}.")
    body = rule.model_dump(mode="json", by_alias=True)
    row = Rule(
        site_id=version.site_id, config_version_id=version.id, rule_key=rule_key, name=rule.name, body=body
    )
    try:
        await repository.add_rule(session, row)
    except IntegrityError as exc:
        raise ConflictError("That rule is already in this version.") from exc
    await audit.record(
        session,
        action="rule.create",
        entity_type=RULE_ENTITY,
        entity_id=str(rule_key),
        actor_user_id=actor_user_id,
        actor_label=actor_label,
        site_id=version.site_id,
        new_value={"version": version.number, **body},
    )
    return row


def parse_rule(row: Rule) -> RuleDef:
    """The saved body as a checked RuleDef."""
    try:
        return RuleDef.model_validate(row.body)
    except ValidationError as exc:
        raise AppError("A saved rule is not valid.") from exc


async def publish(
    session: AsyncSession,
    version_id: uuid.UUID,
    *,
    actor_label: str,
    actor_user_id: uuid.UUID | None = None,
    note: str | None = None,
) -> ConfigVersion:
    version = await require_draft(session, version_id)
    version.note = note
    version.status = PUBLISHED
    version.published_by = actor_label
    version.published_at = utcnow()
    await session.flush()
    await audit.record(
        session,
        action="version.publish",
        entity_type=VERSION_ENTITY,
        entity_id=str(version.id),
        actor_user_id=actor_user_id,
        actor_label=actor_label,
        site_id=version.site_id,
        new_value={"number": version.number, "note": note},
    )
    return version


async def list_versions(session: AsyncSession, site_id: uuid.UUID) -> Sequence[ConfigVersion]:
    return await repository.list_versions(session, site_id)


async def drop_draft_rules_and_version(session: AsyncSession, version: ConfigVersion) -> None:
    """Delete a draft and its rules. Zones go first, through the zones service."""
    await repository.delete_version(session, (await require_draft(session, version.id)))


def rule_out(row: Rule) -> RuleOut:
    d = parse_rule(row)
    return RuleOut(
        rule_key=row.rule_key,
        name=row.name,
        measure=d.measure,
        zone_ids=list(d.zone_ids),
        camera_ids=list(d.camera_ids),
        items=list(d.items),
        compare=d.compare.value,
        value=d.value,
        for_seconds=d.for_seconds,
        severity=d.severity.value,
        cooldown_seconds=d.cooldown_seconds,
        clear_after_seconds=d.clear_after_seconds,
        max_per_hour=d.max_per_hour,
        still=d.still,
        window=d.window,
        permit=d.permit,
        enabled=d.enabled,
        use_case_id=uuid.UUID(d.use_case_id) if d.use_case_id else None,
    )


async def _check_targets(
    session: AsyncSession, site_id: uuid.UUID, body: RuleIn, zone_keys: set[uuid.UUID]
) -> None:
    if body.measure not in MEASURES:
        raise AppError("That measure is not known.", REFUSED)
    if body.compare == Compare.EQ and body.value < 1:
        raise AppError('"Exactly" needs a number of 1 or more. For none, use "is less than 1".', REFUSED)
    if body.permit != "any" and body.measure not in ZONE_MEASURES:
        raise AppError("Only a rule on a zone can depend on a permit.", REFUSED)
    _check_still(body)
    if body.measure in ZONE_MEASURES:
        if not body.zone_ids:
            raise AppError("Pick a zone for this rule.", REFUSED)
        if any(z not in zone_keys for z in body.zone_ids):
            raise AppError("A zone of this rule was not found.", REFUSED)
    if body.measure == PPE_MEASURE:
        # Anyone missing a ticked item is the only meaning (D38): "fewer than 3 without kit" says nothing.
        if body.compare != Compare.GT or body.value != 0:
            raise AppError(
                'A safety kit rule always alerts when anyone is missing a ticked item. Use "more than 0".',
                REFUSED,
            )
        if not body.items:
            raise AppError("Pick at least one safety kit item.", REFUSED)
        if not await ppe.items_exist(session, site_id, body.items):
            raise AppError("A safety kit item of this rule was not found.", REFUSED)
    if body.measure == CAMERA_MEASURE:
        if not body.camera_ids:
            raise AppError("Pick a camera for this rule.", REFUSED)
        for camera_id in body.camera_ids:
            if not await cameras.exists(session, site_id, camera_id):
                raise AppError("A camera of this rule was not found.", REFUSED)


STILL_KEYS = {"window_seconds": "still.window_seconds", "move_limit": "still.move_limit"}


def _check_still(body: RuleIn) -> None:
    """A rule's own "not moving" values (D46): not-moving rules only, inside the settings' limits."""
    if body.still is None:
        return
    if body.measure != STILL_MEASURE:
        raise AppError("Only a not moving rule can say how still counts.", REFUSED)
    for name, key in STILL_KEYS.items():
        d = registry.get(key)
        if d is not None:
            try:
                registry.check_value(d, getattr(body.still, name))
            except ValueError as exc:
                raise AppError(f"How still counts: {exc}", REFUSED) from exc


def _rule_def(rule_key: uuid.UUID, number: int, body: RuleIn) -> RuleDef:
    return RuleDef(
        rule_id=str(rule_key),
        version=number,
        enabled=body.enabled is not False,
        name=body.name.strip() or body.name,
        measure=body.measure,
        zone_ids=tuple(str(z) for z in body.zone_ids) if body.measure in ZONE_MEASURES else (),
        camera_ids=tuple(str(c) for c in body.camera_ids) if body.measure == CAMERA_MEASURE else (),
        items=tuple(str(i) for i in dict.fromkeys(body.items)) if body.measure == PPE_MEASURE else (),
        compare=body.compare,
        value=body.value,
        for_seconds=body.for_seconds,
        severity=body.severity,
        cooldown_seconds=body.cooldown_seconds,
        clear_after_seconds=body.clear_after_seconds,
        max_per_hour=body.max_per_hour,
        still=body.still,
        window=body.window,
        permit=body.permit if body.measure in ZONE_MEASURES else "any",
        use_case_id=str(body.use_case_id) if body.use_case_id else None,
    )


async def create_in_draft(
    session: AsyncSession,
    draft: ConfigVersion,
    body: RuleIn,
    zone_keys: set[uuid.UUID],
    *,
    actor_label: str,
    actor_user_id: uuid.UUID | None,
) -> Rule:
    await _check_targets(session, draft.site_id, body, zone_keys)
    rule = _rule_def(uuid.uuid4(), draft.number, body)
    return await add_rule(session, draft.id, rule, actor_label=actor_label, actor_user_id=actor_user_id)


async def _draft_rule(session: AsyncSession, draft: ConfigVersion, rule_key: uuid.UUID) -> Rule:
    await require_draft(session, draft.id)
    row = await repository.get_rule(session, draft.id, rule_key)
    if row is None:
        raise NotFoundError("That rule was not found.")
    return row


async def saved_rule(session: AsyncSession, draft: ConfigVersion, rule_key: uuid.UUID) -> RuleDef:
    return parse_rule(await _draft_rule(session, draft, rule_key))


async def update_in_draft(
    session: AsyncSession,
    draft: ConfigVersion,
    rule_key: uuid.UUID,
    body: RuleIn,
    zone_keys: set[uuid.UUID],
    *,
    actor_label: str,
    actor_user_id: uuid.UUID | None,
) -> Rule:
    row = await _draft_rule(session, draft, rule_key)
    await _check_targets(session, draft.site_id, body, zone_keys)
    old = dict(row.body)
    if body.enabled is None:
        body = body.model_copy(update={"enabled": old.get("enabled", True)})
    new = _rule_def(rule_key, draft.number, body).model_dump(mode="json", by_alias=True)
    row.name, row.body = new["name"], new
    await session.flush()
    await _audit_rule(session, draft, "rule.update", rule_key, actor_label, actor_user_id, old, new)
    return row


async def switch_in_draft(
    session: AsyncSession,
    draft: ConfigVersion,
    rule_key: uuid.UUID,
    enabled: bool,
    *,
    actor_label: str,
    actor_user_id: uuid.UUID | None,
) -> Rule:
    """Turn one rule on or off, nothing else changes."""
    row = await _draft_rule(session, draft, rule_key)
    old = dict(row.body)
    new = {**old, "enabled": enabled, "version": draft.number}
    row.body = new
    await session.flush()
    await _audit_rule(session, draft, "rule.update", rule_key, actor_label, actor_user_id, old, new)
    return row


async def delete_in_draft(
    session: AsyncSession,
    draft: ConfigVersion,
    rule_key: uuid.UUID,
    *,
    actor_label: str,
    actor_user_id: uuid.UUID | None,
) -> None:
    row = await _draft_rule(session, draft, rule_key)
    old = dict(row.body)
    await repository.delete_rule(session, row)
    new = {"version": draft.number}
    await _audit_rule(session, draft, "rule.delete", rule_key, actor_label, actor_user_id, old, new)


async def _audit_rule(
    session: AsyncSession,
    draft: ConfigVersion,
    action: str,
    rule_key: uuid.UUID,
    actor_label: str,
    actor_user_id: uuid.UUID | None,
    old: dict[str, Any],
    new: dict[str, Any],
) -> None:
    await audit.record(
        session,
        action=action,
        entity_type=RULE_ENTITY,
        entity_id=str(rule_key),
        actor_user_id=actor_user_id,
        actor_label=actor_label,
        site_id=draft.site_id,
        old_value=old,
        new_value=new,
    )


async def name_and_items(session: AsyncSession, rule_key: uuid.UUID) -> tuple[str, list[str]] | None:
    """The rule's name and its safety kit item ids (as text) from its newest version."""
    rule = await repository.newest_by_key(session, rule_key)
    if rule is None:
        return None
    return rule.name, [str(i) for i in rule.body.get("items") or []]
