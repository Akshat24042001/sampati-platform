"""Add vision_status: the published version number vision has loaded.

Revision ID: 0012
Revises: 0011
Create Date: 2026-12-22
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

from backend.app.core.config import get_settings

revision = "0012"
down_revision = "0011"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "vision_status",
        sa.Column("site_id", sa.Uuid(), nullable=False),
        sa.Column("loaded_version", sa.Integer(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["site_id"], ["sites.id"], name="fk_vision_status_site_id_sites"),
        sa.PrimaryKeyConstraint("site_id", name="pk_vision_status"),
    )
    settings = get_settings()
    app, vision = settings.app_user, settings.vision_user
    op.execute(f'REVOKE ALL ON TABLE vision_status FROM "{app}", "{vision}"')
    op.execute(f'GRANT SELECT ON TABLE vision_status TO "{app}"')
    op.execute(f'GRANT SELECT, INSERT, UPDATE ON TABLE vision_status TO "{vision}"')


def downgrade() -> None:
    op.drop_table("vision_status")
