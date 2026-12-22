"""Export marked training pictures as a zip (D48): the pictures, labels.json and coco.json. Audited.

labels.json: {"format": FORMAT, "exported_at", "items": [{id, name, body_area}], "samples": [{id, file,
collection_id, taken_at, source, zone_key, box: {cut, frame}, labels: {item id: yes|no|unsure}}]}.
coco.json: COCO-style per-image classification. images [{id, file_name, width, height}], categories
one per item, annotations one per mark with the person box in pixels and "attributes": {"worn": value}.
"""

from __future__ import annotations

import asyncio
import json
import struct
import tempfile
import uuid
import zipfile
from datetime import datetime
from pathlib import Path
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.core.security import utcnow
from backend.app.modules.logs import service as audit
from backend.app.modules.ppe import service as ppe
from backend.app.modules.training import repository, service
from backend.app.modules.training.models import TrainingSample

FORMAT = "sampati-training-1"
PICTURES = "images"
JPEG_SIZE_MARKERS = frozenset({0xC0, 0xC1, 0xC2})
PNG_SIZE_AT = 16
JPEG_HEADER = 2


def image_size(data: bytes) -> tuple[int, int] | None:
    """(width, height) of a JPEG or PNG from its header, without decoding it."""
    if data.startswith(b"\x89PNG"):
        width, height = struct.unpack(">II", data[PNG_SIZE_AT : PNG_SIZE_AT + 8])
        return int(width), int(height)
    at = JPEG_HEADER
    while at + 9 < len(data):
        if data[at] != 0xFF:
            return None
        marker, length = data[at + 1], struct.unpack(">H", data[at + 2 : at + 4])[0]
        if marker in JPEG_SIZE_MARKERS:
            height, width = struct.unpack(">HH", data[at + 5 : at + 9])
            return int(width), int(height)
        at += 2 + int(length)
    return None


def _coco(entries: list[dict[str, Any]], items: list[dict[str, str]], sizes: list[tuple[int, int]]) -> Any:
    category = {item["id"]: n for n, item in enumerate(items, start=1)}
    images: list[dict[str, Any]] = []
    notes: list[dict[str, Any]] = []
    for number, (entry, (width, height)) in enumerate(zip(entries, sizes, strict=True), start=1):
        images.append({"id": number, "file_name": entry["file"], "width": width, "height": height})
        cut = entry["box"]["cut"]
        bbox = [cut["x1"] * width, cut["y1"] * height, (cut["x2"] - cut["x1"]) * width]
        bbox.append((cut["y2"] - cut["y1"]) * height)
        for item_id, value in entry["labels"].items():
            notes.append(
                {
                    "id": len(notes) + 1,
                    "image_id": number,
                    "category_id": category[item_id],
                    "bbox": [round(v, 1) for v in bbox],
                    "attributes": {"worn": value},
                }
            )
    cats = [{"id": category[i["id"]], "name": i["name"], "supercategory": "safety kit"} for i in items]
    return {"info": {"description": FORMAT}, "images": images, "categories": cats, "annotations": notes}


def write_zip(
    entries: list[dict[str, Any]], files: list[Path], items: list[dict[str, str]], now: datetime
) -> Path:
    """Worker thread: the zip in a temporary file, which the route deletes after sending."""
    with tempfile.NamedTemporaryFile(prefix="sampati-training-", suffix=".zip", delete=False) as handle:
        out = Path(handle.name)
    sizes: list[tuple[int, int]] = []
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as archive:
        for entry, path in zip(entries, files, strict=True):
            data = path.read_bytes()
            sizes.append(image_size(data) or (0, 0))
            archive.writestr(entry["file"], data)
        labels = {"format": FORMAT, "exported_at": now.isoformat(), "items": items, "samples": entries}
        archive.writestr("labels.json", json.dumps(labels, indent=1))
        archive.writestr("coco.json", json.dumps(_coco(entries, items, sizes), indent=1))
    return out


def _entry(row: TrainingSample, path: Path, labels: dict[str, str]) -> dict[str, Any]:
    return {
        "id": str(row.id),
        "file": f"{PICTURES}/{row.id}{path.suffix}",
        "collection_id": str(row.collection_id),
        "taken_at": row.taken_at.isoformat(),
        "source": row.source,
        "zone_key": None if row.zone_key is None else str(row.zone_key),
        "box": service.sample_box(row).model_dump(),
        "labels": labels,
    }


async def export_zip(
    session: AsyncSession,
    site_id: uuid.UUID,
    collection_id: uuid.UUID | None,
    *,
    actor: str,
    actor_id: uuid.UUID,
) -> Path:
    if collection_id is not None:
        await service.get_collection(session, site_id, collection_id)
    rows = await repository.samples(session, site_id, collection_id, marked_only=True)
    outs = {s.id: s.labels for s in await service.sample_outs(session, rows)}
    kit = await ppe.list_items(session, site_id, actor_label=actor, actor_user_id=actor_id)
    items = [{"id": str(i.id), "name": i.name, "body_area": i.body_area} for i in kit]
    entries, files = [], []
    for row in rows:
        path = service.file_of(row)
        if path is not None:
            entries.append(_entry(row, path, dict(outs[row.id])))
            files.append(path)
    await audit.record(
        session,
        action="training.export",
        entity_type=service.SAMPLE,
        actor_label=actor,
        actor_user_id=actor_id,
        site_id=site_id,
        new_value={
            "collection_id": None if collection_id is None else str(collection_id),
            "pictures": len(files),
        },
    )
    return await asyncio.to_thread(write_zip, entries, files, items, utcnow())
