from __future__ import annotations

import uuid

from pydantic import BaseModel


class RuleOut(BaseModel):
    rule_key: uuid.UUID
    name: str
    measure: str
    zone_ids: list[str]
    compare: str
    value: float
    for_seconds: int
    severity: str
