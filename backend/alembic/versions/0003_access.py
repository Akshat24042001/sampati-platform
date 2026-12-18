"""Create roles, role_permissions, users, sessions and seed the roles of blueprint 9.1.

Revision ID: 0003
Revises: 0002
Create Date: 2026-12-18
"""

from __future__ import annotations

import uuid

import sqlalchemy as sa
from alembic import op

from backend.app.core.config import get_settings

revision = "0003"
down_revision = "0002"
branch_labels = None
depends_on = None

VIEWS = ["today.view", "live.view", "reports.view"]
ADMIN_PERMISSIONS = [
    *VIEWS,
    "incidents.acknowledge",
    "incidents.mark",
    "cameras.manage",
    "zones.manage",
    "rules.manage",
    "shifts.manage",
    "settings.manage",
    "audit.view",
]
OWNER_PERMISSIONS = [*ADMIN_PERMISSIONS, "users.manage", "roles.manage", "support.access"]
ROLES: dict[str, tuple[str, list[str]]] = {
    "Owner": ("Everything, including roles and overrides", OWNER_PERMISSIONS),
    "Admin": ("Cameras, zones, rules, shifts, settings", ADMIN_PERMISSIONS),
    "Supervisor": (
        "Today, Live, acknowledge and mark incidents",
        ["today.view", "live.view", "incidents.acknowledge", "incidents.mark"],
    ),
    "Viewer": ("Today and Reports, read only", ["today.view", "reports.view"]),
    "Support": ("Sampati staff, off by default, time limited, fully logged", ["support.access"]),
}


def upgrade() -> None:
    roles = op.create_table(
        "roles",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("name", sa.String(length=50), nullable=False),
        sa.Column("description", sa.String(length=300), nullable=False),
        sa.PrimaryKeyConstraint("id", name="pk_roles"),
        sa.UniqueConstraint("name", name="uq_roles_name"),
    )
    perms = op.create_table(
        "role_permissions",
        sa.Column("role_id", sa.Uuid(), nullable=False),
        sa.Column("permission", sa.String(length=100), nullable=False),
        sa.ForeignKeyConstraint(
            ["role_id"], ["roles.id"], name="fk_role_permissions_role_id_roles", ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("role_id", "permission", name="pk_role_permissions"),
    )
    op.create_table(
        "users",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("username", sa.String(length=100), nullable=False),
        sa.Column("password_hash", sa.String(length=255), nullable=False),
        sa.Column("role_id", sa.Uuid(), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("failed_attempts", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("locked_until", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_login_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.ForeignKeyConstraint(["role_id"], ["roles.id"], name="fk_users_role_id_roles"),
        sa.PrimaryKeyConstraint("id", name="pk_users"),
        sa.UniqueConstraint("username", name="uq_users_username"),
    )
    op.create_table(
        "sessions",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("refresh_hash", sa.String(length=64), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("source_ip", sa.String(length=64), nullable=True),
        sa.ForeignKeyConstraint(
            ["user_id"], ["users.id"], name="fk_sessions_user_id_users", ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("id", name="pk_sessions"),
        sa.UniqueConstraint("refresh_hash", name="uq_sessions_refresh_hash"),
    )
    op.create_index("ix_sessions_user_id", "sessions", ["user_id"])
    role_rows = []
    perm_rows: list[dict[str, uuid.UUID | str]] = []
    for name, (description, granted) in ROLES.items():
        role_id = uuid.uuid4()
        role_rows.append({"id": role_id, "name": name, "description": description})
        perm_rows.extend({"role_id": role_id, "permission": p} for p in granted)
    op.bulk_insert(roles, role_rows)
    op.bulk_insert(perms, perm_rows)
    app_role = get_settings().app_user
    for table in ("roles", "role_permissions", "users", "sessions"):
        op.execute(f'GRANT SELECT, INSERT, UPDATE, DELETE ON TABLE {table} TO "{app_role}"')


def downgrade() -> None:
    op.drop_index("ix_sessions_user_id", table_name="sessions")
    op.drop_table("sessions")
    op.drop_table("users")
    op.drop_table("role_permissions")
    op.drop_table("roles")
