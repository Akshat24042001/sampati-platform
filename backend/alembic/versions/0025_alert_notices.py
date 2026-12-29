"""alert_notices: one message a day about a weak connection, not one per drop (D67).

Revision ID: 0025
Revises: 0024
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

from backend.app.core.config import get_settings

revision: str = "0025"
down_revision: str | None = "0024"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "alert_notices",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("site_id", sa.Uuid(), nullable=False),
        sa.Column("kind", sa.String(length=20), nullable=False),
        sa.Column("subject_id", sa.Uuid(), nullable=False),
        sa.Column("day", sa.Date(), nullable=False),
        sa.Column("sent_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["site_id"], ["sites.id"], name="fk_alert_notices_site_id_sites"),
        sa.PrimaryKeyConstraint("id", name="pk_alert_notices"),
        sa.UniqueConstraint("site_id", "kind", "subject_id", "day", name="uq_alert_notices_once"),
    )
    settings = get_settings()
    op.execute(f'REVOKE ALL ON TABLE alert_notices FROM "{settings.app_user}", "{settings.vision_user}"')
    op.execute(f'GRANT SELECT, INSERT ON TABLE alert_notices TO "{settings.app_user}"')


def downgrade() -> None:
    op.drop_table("alert_notices")
