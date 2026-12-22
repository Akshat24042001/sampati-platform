"""Add config_versions.note: a short note written when a version is published (blueprint 4.4).

Revision ID: 0011
Revises: 0010
Create Date: 2026-12-22
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0011"
down_revision = "0010"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("config_versions", sa.Column("note", sa.String(length=300), nullable=True))


def downgrade() -> None:
    op.drop_column("config_versions", "note")
