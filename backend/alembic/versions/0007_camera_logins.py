"""Cameras gain stream fields and an encrypted password. The vision role cannot read the password.

Revision ID: 0007
Revises: 0006
Create Date: 2026-12-19
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

from backend.app.core.config import get_settings

revision = "0007"
down_revision = "0006"
branch_labels = None
depends_on = None

NEW_COLUMNS: tuple[tuple[str, sa.types.TypeEngine], ...] = (  # type: ignore[type-arg]
    ("host", sa.String(length=255)),
    ("port", sa.Integer()),
    ("main_path", sa.Text()),
    ("sub_path", sa.Text()),
    ("username", sa.String(length=200)),
    ("password_enc", sa.LargeBinary()),
    ("privacy_confirmed_at", sa.DateTime(timezone=True)),
    ("privacy_confirmed_by", sa.String(length=200)),
)
# What vision may read: every column but the password.
VISION_COLUMNS = (
    "id, site_id, name, source_kind, file_path, enabled, created_at, "
    "host, port, main_path, sub_path, username, privacy_confirmed_at, privacy_confirmed_by"
)


def upgrade() -> None:
    for name, kind in NEW_COLUMNS:
        op.add_column("cameras", sa.Column(name, kind, nullable=True))
    vision = get_settings().vision_user
    op.execute(f'REVOKE SELECT ON TABLE cameras FROM "{vision}"')
    op.execute(f'GRANT SELECT ({VISION_COLUMNS}) ON TABLE cameras TO "{vision}"')


def downgrade() -> None:
    vision = get_settings().vision_user
    op.execute(f'REVOKE SELECT ON TABLE cameras FROM "{vision}"')
    for name, _ in reversed(NEW_COLUMNS):
        op.drop_column("cameras", name)
    op.execute(f'GRANT SELECT ON TABLE cameras TO "{vision}"')
