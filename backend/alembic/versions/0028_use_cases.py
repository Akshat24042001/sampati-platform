"""use_cases: the library Aivaura sells from, and room for a longer signed list (D73).

Revision ID: 0028
Revises: 0027
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

from backend.app.core.config import get_settings

revision: str = "0028"
down_revision: str | None = "0027"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.alter_column("site_feature_sets", "body", type_=sa.Text(), existing_nullable=False)
    op.create_table(
        "use_cases",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("name", sa.String(100), nullable=False, unique=True),
        sa.Column("help", sa.String(300), nullable=False, server_default=""),
        sa.Column("measure", sa.String(40), nullable=False),
        sa.Column("compare", sa.String(5), nullable=False),
        sa.Column("value", sa.Float(), nullable=False),
        sa.Column("value_open", sa.Boolean(), nullable=False),
        sa.Column("for_seconds", sa.Integer(), nullable=False),
        sa.Column("severity", sa.String(10), nullable=False),
        sa.Column("window", postgresql.JSONB(), nullable=True),
        sa.Column("permit", sa.String(10), nullable=False),
        sa.Column("packs", postgresql.JSONB(), nullable=False),
        sa.Column("retired", sa.Boolean(), nullable=False),
        sa.Column("price", sa.LargeBinary(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )
    settings = get_settings()
    op.execute(f'REVOKE ALL ON TABLE use_cases FROM "{settings.app_user}", "{settings.vision_user}"')
    op.execute(f'GRANT SELECT, INSERT, UPDATE ON TABLE use_cases TO "{settings.app_user}"')


def downgrade() -> None:
    op.drop_table("use_cases")
    op.alter_column("site_feature_sets", "body", type_=sa.String(4000), existing_nullable=False)
