"""Add cameras.view (Owner, Admin, Supervisor, Viewer) and cameras.edit (Owner, Admin) for the camera wizard.

Revision ID: 0008
Revises: 0007
Create Date: 2026-12-19
"""

from __future__ import annotations

from alembic import op

revision = "0008"
down_revision = "0007"
branch_labels = None
depends_on = None

GRANTS: dict[str, tuple[str, ...]] = {
    "cameras.view": ("Owner", "Admin", "Supervisor", "Viewer"),
    "cameras.edit": ("Owner", "Admin"),
}


def upgrade() -> None:
    for permission, roles in GRANTS.items():
        names = ", ".join(f"'{r}'" for r in roles)
        op.execute(
            "INSERT INTO role_permissions (role_id, permission) "
            f"SELECT id, '{permission}' FROM roles WHERE name IN ({names}) "
            "ON CONFLICT DO NOTHING"
        )


def downgrade() -> None:
    names = ", ".join(f"'{p}'" for p in GRANTS)
    op.execute(f"DELETE FROM role_permissions WHERE permission IN ({names})")
