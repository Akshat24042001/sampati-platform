"""Safety kit items and "Test now" (D34, D38). Every change writes an audit entry in the same transaction.

Vision reads enabled items on its config poll and answers test requests; the backend never runs a model.
"""

from __future__ import annotations

import os
import uuid
from collections.abc import Sequence
from pathlib import Path
from typing import Any

from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.core.errors import ConflictError, NotFoundError
from backend.app.modules.cameras import service as cameras
from backend.app.modules.logs import service as audit
from backend.app.modules.ppe import repository
from backend.app.modules.ppe.models import PpeItem, PpeTest
from backend.app.modules.ppe.schemas import PpeItemIn, PpeItemPatch, PpeTestIn

ITEM_ENTITY = "ppe_item"
TEST_ENTITY = "ppe_test"
PENDING = "pending"
DEFAULT_TEST_DIR = Path(__file__).resolve().parents[4] / "local" / "ppe-test"
NAME_TAKEN = "An item with that name already exists."
NO_ITEM = "That safety kit item was not found."
NO_TEST = "That test was not found."
NO_PICTURE = "This test has no picture."
# Seeded the first time a site opens the list. All are Preview: the model has not been measured on site.
DEFAULT_ITEMS: tuple[tuple[str, str, str], ...] = (
    ("Helmet", "helmet. hard hat.", "head"),
    ("Safety vest", "safety vest. reflective vest. high visibility vest.", "torso"),
    ("Goggles", "safety goggles. goggles.", "head"),
    ("Gloves", "gloves.", "hands"),
    ("Safety shoes", "safety shoes. boots.", "feet"),
)


def test_dir() -> Path:
    return Path(os.environ.get("SAMPATI_PPE_TEST_DIR", str(DEFAULT_TEST_DIR))).resolve()


def _value(row: PpeItem) -> dict[str, Any]:
    return {"name": row.name, "words": row.words, "body_area": row.body_area, "enabled": row.enabled}


async def list_items(
    session: AsyncSession, site_id: uuid.UUID, *, actor_label: str, actor_user_id: uuid.UUID | None = None
) -> Sequence[PpeItem]:
    """The site's items. A site with none yet gets the five defaults (audited)."""
    found = await repository.items(session, site_id)
    if found:
        return found
    for name, words, area in DEFAULT_ITEMS:
        row = PpeItem(site_id=site_id, name=name, words=words, body_area=area, enabled=True)
        await repository.add(session, row)
        await audit.record(
            session,
            action="ppe_item.create",
            entity_type=ITEM_ENTITY,
            entity_id=str(row.id),
            actor_label=actor_label,
            actor_user_id=actor_user_id,
            site_id=site_id,
            new_value=_value(row),
            reason="default items",
        )
    return await repository.items(session, site_id)


async def create_item(
    session: AsyncSession,
    site_id: uuid.UUID,
    body: PpeItemIn,
    *,
    actor_label: str,
    actor_user_id: uuid.UUID | None = None,
) -> PpeItem:
    row = PpeItem(site_id=site_id, **body.model_dump())
    try:
        async with session.begin_nested():
            await repository.add(session, row)
    except IntegrityError as exc:
        raise ConflictError(NAME_TAKEN) from exc
    await audit.record(
        session,
        action="ppe_item.create",
        entity_type=ITEM_ENTITY,
        entity_id=str(row.id),
        actor_label=actor_label,
        actor_user_id=actor_user_id,
        site_id=site_id,
        new_value=_value(row),
    )
    return row


async def update_item(
    session: AsyncSession,
    site_id: uuid.UUID,
    item_id: uuid.UUID,
    body: PpeItemPatch,
    *,
    actor_label: str,
    actor_user_id: uuid.UUID | None = None,
) -> PpeItem:
    row = await repository.item(session, site_id, item_id)
    if row is None:
        raise NotFoundError(NO_ITEM)
    old = _value(row)
    for key, value in body.model_dump(exclude_none=True).items():
        setattr(row, key, value)
    try:
        async with session.begin_nested():
            await session.flush()
    except IntegrityError as exc:
        raise ConflictError(NAME_TAKEN) from exc
    await audit.record(
        session,
        action="ppe_item.update",
        entity_type=ITEM_ENTITY,
        entity_id=str(row.id),
        actor_label=actor_label,
        actor_user_id=actor_user_id,
        site_id=site_id,
        old_value=old,
        new_value=_value(row),
    )
    return row


async def request_test(
    session: AsyncSession,
    site_id: uuid.UUID,
    body: PpeTestIn,
    *,
    actor_label: str,
    actor_user_id: uuid.UUID | None = None,
) -> PpeTest:
    """A test request for vision to pick up on its next poll."""
    if not await cameras.exists(session, site_id, body.camera_id):
        raise NotFoundError("That camera was not found.")
    for item_id in body.item_ids:
        if await repository.item(session, site_id, item_id) is None:
            raise NotFoundError(NO_ITEM)
    ids = [str(i) for i in dict.fromkeys(body.item_ids)]
    row = PpeTest(site_id=site_id, camera_id=body.camera_id, item_ids=ids, status=PENDING)
    await repository.add(session, row)
    await audit.record(
        session,
        action="ppe_test.create",
        entity_type=TEST_ENTITY,
        entity_id=str(row.id),
        actor_label=actor_label,
        actor_user_id=actor_user_id,
        site_id=site_id,
        new_value={"camera_id": str(body.camera_id), "item_ids": ids},
    )
    return row


async def get_test(session: AsyncSession, site_id: uuid.UUID, test_id: uuid.UUID) -> PpeTest:
    row = await repository.test(session, site_id, test_id)
    if row is None:
        raise NotFoundError(NO_TEST)
    return row


async def items_exist(session: AsyncSession, site_id: uuid.UUID, item_ids: Sequence[uuid.UUID]) -> bool:
    known = {row.id for row in await repository.items(session, site_id)}
    return all(i in known for i in item_ids)


def picture_path(test_id: uuid.UUID) -> Path | None:
    """The test picture vision wrote, only ever inside the test folder."""
    root = test_dir()
    path = (root / f"{test_id}.jpg").resolve()
    return path if path.is_relative_to(root) and path.is_file() else None


async def picture_file(session: AsyncSession, site_id: uuid.UUID, test_id: uuid.UUID) -> Path:
    row = await get_test(session, site_id, test_id)
    path = picture_path(row.id)
    if path is None:
        raise NotFoundError(NO_PICTURE)
    return path


async def names_of(session: AsyncSession, item_ids: Sequence[uuid.UUID]) -> list[str]:
    return await repository.names_of(session, item_ids)
