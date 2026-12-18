"""Create setting_values and add the settings.view and settings.edit permissions.

Revision ID: 0004
Revises: 0003
Create Date: 2026-12-18
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

from backend.app.core.config import get_settings

revision = "0004"
down_revision = "0003"
branch_labels = None
depends_on = None

NEW_PERMISSIONS = ("settings.view", "settings.edit")
ROLES_WITH_SETTINGS = ("Owner", "Admin")


def upgrade() -> None:
    op.create_table(
        "setting_values",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("site_id", sa.Uuid(), nullable=False),
        sa.Column("key", sa.String(length=100), nullable=False),
        sa.Column("level", sa.String(length=10), nullable=False),
        sa.Column("target_id", sa.Uuid(), nullable=True),
        sa.Column("value", postgresql.JSONB(), nullable=False),
        sa.Column("updated_by", sa.String(length=200), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.ForeignKeyConstraint(["site_id"], ["sites.id"], name="fk_setting_values_site_id_sites"),
        sa.PrimaryKeyConstraint("id", name="pk_setting_values"),
        sa.UniqueConstraint(
            "site_id",
            "key",
            "level",
            "target_id",
            name="uq_setting_values_site_id",
            postgresql_nulls_not_distinct=True,
        ),
    )
    app_role = get_settings().app_user
    op.execute(f'GRANT SELECT, INSERT, UPDATE, DELETE ON TABLE setting_values TO "{app_role}"')
    conn = op.get_bind()
    for role in ROLES_WITH_SETTINGS:
        role_id = conn.execute(sa.text("SELECT id FROM roles WHERE name = :n"), {"n": role}).scalar_one()
        for permission in NEW_PERMISSIONS:
            conn.execute(
                sa.text("INSERT INTO role_permissions (role_id, permission) VALUES (:r, :p)"),
                {"r": role_id, "p": permission},
            )


def downgrade() -> None:
    op.get_bind().execute(
        sa.text("DELETE FROM role_permissions WHERE permission = ANY(:p)"), {"p": list(NEW_PERMISSIONS)}
    )
    op.drop_table("setting_values")
