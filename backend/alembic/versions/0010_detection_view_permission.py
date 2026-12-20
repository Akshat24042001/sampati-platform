"""Add cameras.detection_view (Owner, Admin) for the Detection view (blueprint 3.4).

Revision ID: 0010
Revises: 0009
Create Date: 2026-12-20
"""

from __future__ import annotations

from alembic import op

revision = "0010"
down_revision = "0009"
branch_labels = None
depends_on = None

PERMISSION = "cameras.detection_view"
ROLES = ("Owner", "Admin")


def upgrade() -> None:
    names = ", ".join(f"'{r}'" for r in ROLES)
    op.execute(
        "INSERT INTO role_permissions (role_id, permission) "
        f"SELECT id, '{PERMISSION}' FROM roles WHERE name IN ({names}) "
        "ON CONFLICT DO NOTHING"
    )


def downgrade() -> None:
    op.execute(f"DELETE FROM role_permissions WHERE permission = '{PERMISSION}'")
