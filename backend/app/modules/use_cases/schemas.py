"""Shapes of the use case library (D73). Only the provider replies carry a price."""

from __future__ import annotations

import uuid

from pydantic import BaseModel, Field

from backend.app.modules.rules.schemas import MAX_SECONDS, MAX_VALUE
from contracts.rules import Compare, PermitNeed, RuleWindow, Severity

MAX_PRICE = 1_000_000
MAX_PACKS = 10


class UseCaseEdit(BaseModel):
    """What can still be changed on a saved use case."""

    name: str = Field(min_length=1, max_length=100)
    help: str = Field(default="", max_length=300)
    for_seconds: int = Field(ge=0, le=MAX_SECONDS)
    severity: Severity
    window: RuleWindow | None = None
    permit: PermitNeed = "any"
    packs: list[str] = Field(default_factory=list, max_length=MAX_PACKS)
    retired: bool = False
    # Rupees per camera a month for this client. Kept encrypted, never on a client's screen.
    price: int | None = Field(default=None, ge=0, le=MAX_PRICE)


class UseCaseIn(UseCaseEdit):
    measure: str
    compare: Compare
    value: float = Field(ge=0, le=MAX_VALUE)
    value_open: bool = False


class ClientUseCase(BaseModel):
    """What a client's Rules screen needs to start a rule."""

    id: uuid.UUID
    name: str
    help: str
    measure: str
    compare: str
    value: float
    value_open: bool
    for_seconds: int
    severity: str
    window: RuleWindow | None
    permit: PermitNeed
    cameras: int | None = None  # how many it may run on, None is no limit
    cameras_used: int = 0


class UseCaseOut(ClientUseCase):
    packs: list[str]
    retired: bool
    price: int | None


class RuleChoicesOut(BaseModel):
    """`only_these`: a new rule must be one of the use cases. False: any rule can be made."""

    only_these: bool
    use_cases: list[ClientUseCase]
