"""Give Admin users.manage, so Owner and Admin can use the Users screen (A-08).

Revision ID: 0021
Revises: 0020
Create Date: 2026-12-23
"""

from __future__ import annotations

from alembic import op

revision = "0021"
down_revision = "0020"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        "INSERT INTO role_permissions (role_id, permission) "
        "SELECT id, 'users.manage' FROM roles WHERE name = 'Admin' ON CONFLICT DO NOTHING"
    )


def downgrade() -> None:
    op.execute(
        "DELETE FROM role_permissions WHERE permission = 'users.manage' "
        "AND role_id IN (SELECT id FROM roles WHERE name = 'Admin')"
    )
