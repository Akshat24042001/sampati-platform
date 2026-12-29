"""Provider login, signed feature sets, account details, and access per person (D68, D69).

Revision ID: 0026
Revises: 0025
"""

from __future__ import annotations

import uuid
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

from backend.app.core.config import get_settings

revision: str = "0026"
down_revision: str | None = "0025"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

PROVIDER = "Provider"
PROVIDER_MANAGE = "provider.manage"
NEW_TABLES = ("provider_accounts", "site_feature_sets", "site_secrets")


def _stamp(name: str) -> sa.Column[object]:
    return sa.Column(name, sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now())


def _tables() -> None:
    op.create_table(
        "provider_accounts",
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("public_key", sa.String(length=64), nullable=False),
        sa.Column("key_salt", sa.String(length=64), nullable=False),
        sa.Column("totp_secret", sa.LargeBinary(), nullable=False),
        sa.Column("last_step", sa.BigInteger(), nullable=False, server_default="0"),
        sa.Column("recovery_hash", sa.String(length=255), nullable=True),
        _stamp("created_at"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], name="fk_provider_accounts_user_id_users"),
        sa.PrimaryKeyConstraint("user_id", name="pk_provider_accounts"),
    )
    op.create_table(
        "site_feature_sets",
        sa.Column("number", sa.Integer(), nullable=False, autoincrement=False),
        sa.Column("body", sa.String(length=4000), nullable=False),
        sa.Column("signature", sa.String(length=128), nullable=False),
        sa.Column("created_by", sa.String(length=100), nullable=False),
        _stamp("created_at"),
        sa.PrimaryKeyConstraint("number", name="pk_site_feature_sets"),
    )
    op.create_table(
        "site_secrets",
        sa.Column("name", sa.String(length=50), nullable=False),
        sa.Column("value", sa.LargeBinary(), nullable=False),
        sa.Column("hint", sa.String(length=8), nullable=False),
        sa.Column("updated_by", sa.String(length=100), nullable=False),
        _stamp("updated_at"),
        sa.PrimaryKeyConstraint("name", name="pk_site_secrets"),
    )


def _permissions() -> None:
    copy = (
        "INSERT INTO role_permissions (role_id, permission) "
        "SELECT role_id, '{new}' FROM role_permissions WHERE permission = '{old}' ON CONFLICT DO NOTHING"
    )
    op.execute(copy.format(new="permits.manage", old="zones.manage"))
    op.execute(copy.format(new="permits.view", old="today.view"))
    op.execute(copy.format(new="reports.view", old="incidents.view"))
    roles = sa.table("roles", sa.column("id", sa.Uuid()), sa.column("name"), sa.column("description"))
    op.bulk_insert(
        roles, [{"id": uuid.uuid4(), "name": PROVIDER, "description": "Aivaura, sets what the site has"}]
    )
    op.execute(
        "INSERT INTO role_permissions (role_id, permission) SELECT p.id, rp.permission FROM roles p, "
        f"role_permissions rp JOIN roles o ON o.id = rp.role_id WHERE p.name = '{PROVIDER}' "
        "AND o.name = 'Owner'"
    )
    op.execute(
        "INSERT INTO role_permissions (role_id, permission) "
        f"SELECT id, '{PROVIDER_MANAGE}' FROM roles WHERE name = '{PROVIDER}'"
    )


def upgrade() -> None:
    _tables()
    for name in ("features", "camera_ids"):
        op.add_column("users", sa.Column(name, JSONB(none_as_null=True), nullable=True))
    _permissions()
    settings = get_settings()
    for table in NEW_TABLES:
        op.execute(f'REVOKE ALL ON TABLE {table} FROM "{settings.app_user}", "{settings.vision_user}"')
    app = settings.app_user
    op.execute(f'GRANT SELECT, INSERT, UPDATE ON TABLE provider_accounts TO "{app}"')
    op.execute(f'GRANT SELECT, INSERT ON TABLE site_feature_sets TO "{app}"')
    op.execute(f'GRANT SELECT, INSERT, UPDATE, DELETE ON TABLE site_secrets TO "{app}"')
    # The camera program checks the signed list by itself. It reads nothing else of the login.
    op.execute(f'GRANT SELECT (public_key) ON TABLE provider_accounts TO "{settings.vision_user}"')
    op.execute(f'GRANT SELECT ON TABLE site_feature_sets TO "{settings.vision_user}"')


def downgrade() -> None:
    for table in NEW_TABLES:
        op.drop_table(table)
    op.drop_column("users", "camera_ids")
    op.drop_column("users", "features")
    op.execute(f"DELETE FROM users WHERE role_id IN (SELECT id FROM roles WHERE name = '{PROVIDER}')")
    op.execute(f"DELETE FROM roles WHERE name = '{PROVIDER}'")
    op.execute("DELETE FROM role_permissions WHERE permission IN ('permits.manage', 'permits.view')")
