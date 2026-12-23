"""zones.purpose: the purpose each version was saved with, for Undo (D47).

Revision ID: 0018
Revises: 0017
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0018"
down_revision: str | None = "0017"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("zones", sa.Column("purpose", sa.String(length=20), nullable=True))
    # Existing zones get the purpose stored today, once. Published rows are locked, so unlock for this.
    op.execute("ALTER TABLE zones DISABLE TRIGGER zones_locked")
    op.execute(
        "UPDATE zones SET purpose = s.value #>> '{}' FROM setting_values s "
        "WHERE s.key = 'zone.type' AND s.level = 'zone' "
        "AND s.target_id = zones.zone_key AND s.site_id = zones.site_id"
    )
    op.execute("ALTER TABLE zones ENABLE TRIGGER zones_locked")


def downgrade() -> None:
    op.drop_column("zones", "purpose")
