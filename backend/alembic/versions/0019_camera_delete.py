"""cameras.deleted_at and deleted_by: a removed camera is hidden, its row and history stay.

Revision ID: 0019
Revises: 0018
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

from backend.app.core.config import get_settings

revision: str = "0019"
down_revision: str | None = "0018"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("cameras", sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("cameras", sa.Column("deleted_by", sa.String(length=200), nullable=True))
    # Vision may read camera columns one by one (0007), and it reads every column but the password.
    vision = get_settings().vision_user
    op.execute(f'GRANT SELECT (deleted_at, deleted_by) ON TABLE cameras TO "{vision}"')


def downgrade() -> None:
    op.drop_column("cameras", "deleted_by")
    op.drop_column("cameras", "deleted_at")
