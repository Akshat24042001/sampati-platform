"""ai_looks: each question to Claude about a blocked camera, with what it used (D70).

Revision ID: 0027
Revises: 0026
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

from backend.app.core.config import get_settings

revision: str = "0027"
down_revision: str | None = "0026"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "ai_looks",
        sa.Column("incident_id", sa.Uuid(), primary_key=True),
        sa.Column("site_id", sa.Uuid(), nullable=False),
        sa.Column("asked_at", sa.DateTime(timezone=True), nullable=False, index=True),
        sa.Column("thing", sa.String(20), nullable=True),
        sa.Column("input_tokens", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("output_tokens", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("error", sa.String(60), nullable=True),
    )
    settings = get_settings()
    op.execute(f'REVOKE ALL ON TABLE ai_looks FROM "{settings.app_user}", "{settings.vision_user}"')
    op.execute(f'GRANT SELECT, INSERT ON TABLE ai_looks TO "{settings.app_user}"')


def downgrade() -> None:
    op.drop_table("ai_looks")
