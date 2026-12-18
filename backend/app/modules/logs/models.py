"""The audit_log table. The app database role can only INSERT and SELECT (migration 0002).

The table is defined once in `contracts.db.tables` (D26) because `vision` inserts into it too.
"""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from sqlalchemy.orm import Mapped

from backend.app.core.database import Base
from contracts.db.tables import audit_log


class AuditLog(Base):
    __table__ = audit_log

    id: Mapped[uuid.UUID]
    created_at: Mapped[datetime]
    site_id: Mapped[uuid.UUID | None]
    actor_user_id: Mapped[uuid.UUID | None]
    actor_label: Mapped[str]
    action: Mapped[str]
    entity_type: Mapped[str]
    entity_id: Mapped[str | None]
    old_value: Mapped[dict[str, Any] | None]
    new_value: Mapped[dict[str, Any] | None]
    source_ip: Mapped[str | None]
    reason: Mapped[str | None]
