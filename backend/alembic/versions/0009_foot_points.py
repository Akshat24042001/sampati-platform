"""Add foot_points (recent foot positions per camera, positions only).

Revision ID: 0009
Revises: 0008
Create Date: 2026-12-19
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

from backend.app.core.config import get_settings

revision = "0009"
down_revision = "0008"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "foot_points",
        sa.Column("site_id", sa.Uuid(), nullable=False),
        sa.Column("camera_id", sa.Uuid(), nullable=False),
        sa.Column("slot", sa.Integer(), nullable=False),
        sa.Column("x", sa.Double(), nullable=False),
        sa.Column("y", sa.Double(), nullable=False),
        sa.Column("ts", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["site_id"], ["sites.id"], name="fk_foot_points_site_id_sites"),
        sa.PrimaryKeyConstraint("site_id", "camera_id", "slot", name="pk_foot_points"),
    )
    settings = get_settings()
    app, vision = settings.app_user, settings.vision_user
    op.execute(f'REVOKE ALL ON TABLE foot_points FROM "{app}", "{vision}"')
    op.execute(f'GRANT SELECT ON TABLE foot_points TO "{app}"')
    op.execute(f'GRANT SELECT, INSERT, UPDATE ON TABLE foot_points TO "{vision}"')


def downgrade() -> None:
    op.drop_table("foot_points")
