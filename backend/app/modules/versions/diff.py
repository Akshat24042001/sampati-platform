"""See changes: old and new values of each zone and rule, side by side (blueprint 4.4). Pure functions."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from backend.app.modules.versions.schemas import FieldChange, ItemChange, Kind

Snapshot = Mapping[str, Mapping[str, Any]]


def _name(values: Mapping[str, Any]) -> str:
    return str(values.get("name", ""))


def diff_items(kind: Kind, old: Snapshot, new: Snapshot) -> list[ItemChange]:
    """Added, removed and changed items, in a stable order (new items by name, then removed)."""
    out: list[ItemChange] = []
    for key in sorted(new, key=lambda k: (_name(new[k]), k)):
        after = new[key]
        before = old.get(key)
        if before is None:
            fields = [FieldChange(field=f, new=v) for f, v in after.items()]
            out.append(ItemChange(kind=kind, key=key, name=_name(after), change="added", fields=fields))
            continue
        if "enabled" in after:  # rules saved before the switch existed were on
            before = {"enabled": True, **before}
        fields = [
            FieldChange(field=f, old=before.get(f), new=v) for f, v in after.items() if before.get(f) != v
        ]
        if fields:
            out.append(ItemChange(kind=kind, key=key, name=_name(after), change="changed", fields=fields))
    for key in sorted((k for k in old if k not in new), key=lambda k: (_name(old[k]), k)):
        before = old[key]
        fields = [FieldChange(field=f, old=v) for f, v in before.items()]
        out.append(ItemChange(kind=kind, key=key, name=_name(before), change="removed", fields=fields))
    return out
