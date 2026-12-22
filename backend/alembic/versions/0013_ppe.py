"""Safety kit check, Preview (D34, D38): ppe_items, ppe_tests and the ppe.manage permission.

ppe_items are typed in by the admin; vision only reads them. ppe_tests are "Test now" requests: the
backend writes them, vision picks them up and writes the result. Nothing per person is kept.

Revision ID: 0013
Revises: 0012
Create Date: 2026-12-22
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

from backend.app.core.config import get_settings

revision = "0013"
down_revision = "0012"
branch_labels = None
depends_on = None

PERMISSION = "ppe.manage"
ROLES = ("Owner", "Admin")
AREAS = ("head", "torso", "feet", "hands", "any")
STATUSES = ("pending", "done", "failed")


def _in(column: str, values: tuple[str, ...]) -> str:
    return f"{column} IN ({', '.join(repr(v) for v in values)})"


def upgrade() -> None:
    op.create_table(
        "ppe_items",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("site_id", sa.Uuid(), nullable=False),
        sa.Column("name", sa.String(100), nullable=False),
        sa.Column("words", sa.String(500), nullable=False),
        sa.Column("body_area", sa.String(10), nullable=False),
        sa.Column("enabled", sa.Boolean(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint(_in("body_area", AREAS), name="ck_ppe_items_body_area"),
        sa.ForeignKeyConstraint(["site_id"], ["sites.id"], name="fk_ppe_items_site_id_sites"),
        sa.PrimaryKeyConstraint("id", name="pk_ppe_items"),
        sa.UniqueConstraint("site_id", "name", name="uq_ppe_items_site_id"),
    )
    op.create_table(
        "ppe_tests",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("site_id", sa.Uuid(), nullable=False),
        sa.Column("camera_id", sa.Uuid(), nullable=False),
        sa.Column("item_ids", postgresql.JSONB(), nullable=False),
        sa.Column("status", sa.String(10), nullable=False),
        sa.Column("message", sa.Text(), nullable=True),
        sa.Column("result", postgresql.JSONB(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("finished_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint(_in("status", STATUSES), name="ck_ppe_tests_status"),
        sa.ForeignKeyConstraint(["site_id"], ["sites.id"], name="fk_ppe_tests_site_id_sites"),
        sa.ForeignKeyConstraint(["camera_id"], ["cameras.id"], name="fk_ppe_tests_camera_id_cameras"),
        sa.PrimaryKeyConstraint("id", name="pk_ppe_tests"),
    )
    settings = get_settings()
    app, vision = settings.app_user, settings.vision_user
    for table in ("ppe_items", "ppe_tests"):
        op.execute(f'REVOKE ALL ON TABLE {table} FROM "{app}", "{vision}"')
        op.execute(f'GRANT SELECT, INSERT, UPDATE ON TABLE {table} TO "{app}"')
    op.execute(f'GRANT SELECT ON TABLE ppe_items TO "{vision}"')
    op.execute(f'GRANT SELECT, UPDATE ON TABLE ppe_tests TO "{vision}"')
    names = ", ".join(f"'{r}'" for r in ROLES)
    op.execute(
        "INSERT INTO role_permissions (role_id, permission) "
        f"SELECT id, '{PERMISSION}' FROM roles WHERE name IN ({names}) "
        "ON CONFLICT DO NOTHING"
    )


def downgrade() -> None:
    op.execute(f"DELETE FROM role_permissions WHERE permission = '{PERMISSION}'")
    op.drop_table("ppe_tests")
    op.drop_table("ppe_items")
