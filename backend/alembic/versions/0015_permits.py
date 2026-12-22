"""permits: permits to work on a zone (D43). Vision may only read them.

Revision ID: 0015
Revises: 0014
Create Date: 2026-12-22
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

from backend.app.core.config import get_settings

revision = "0015"
down_revision = "0014"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "permits",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("site_id", sa.Uuid(), nullable=False),
        sa.Column("zone_key", sa.Uuid(), nullable=False),
        sa.Column("work", sa.String(200), nullable=False),
        sa.Column("issued_by", sa.String(200), nullable=False),
        sa.Column("opened_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("valid_until", sa.DateTime(timezone=True), nullable=False),
        sa.Column("closed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("closed_by", sa.String(200), nullable=True),
        sa.Column("close_note", sa.String(300), nullable=True),
        sa.ForeignKeyConstraint(["site_id"], ["sites.id"], name="fk_permits_site_id_sites"),
        sa.PrimaryKeyConstraint("id", name="pk_permits"),
    )
    op.create_index("ix_permits_site_zone", "permits", ["site_id", "zone_key"])
    settings = get_settings()
    app, vision = settings.app_user, settings.vision_user
    op.execute(f'REVOKE ALL ON TABLE permits FROM "{app}", "{vision}"')
    op.execute(f'GRANT SELECT, INSERT, UPDATE ON TABLE permits TO "{app}"')
    op.execute(f'GRANT SELECT ON TABLE permits TO "{vision}"')


def downgrade() -> None:
    op.drop_index("ix_permits_site_zone", table_name="permits")
    op.drop_table("permits")
