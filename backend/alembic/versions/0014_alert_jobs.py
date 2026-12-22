"""alert_jobs for Telegram alerts (D39).

Revision ID: 0014
Revises: 0013
Create Date: 2026-12-22
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

from backend.app.core.config import get_settings

revision = "0014"
down_revision = "0013"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "alert_jobs",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("incident_id", sa.Uuid(), nullable=False),
        sa.Column("channel", sa.String(20), nullable=False),
        sa.Column("kind", sa.String(10), nullable=False),
        sa.Column("status", sa.String(10), nullable=False),
        sa.Column("attempts", sa.Integer(), nullable=False),
        sa.Column("next_try_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("last_error", sa.String(300), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("sent_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint("kind IN ('opened', 'closed')", name="ck_alert_jobs_kind"),
        sa.CheckConstraint("status IN ('pending', 'sent', 'failed')", name="ck_alert_jobs_status"),
        sa.ForeignKeyConstraint(
            ["incident_id"], ["incidents.id"], name="fk_alert_jobs_incident_id_incidents", ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("id", name="pk_alert_jobs"),
        sa.UniqueConstraint("incident_id", "channel", "kind", name="uq_alert_jobs_once"),
    )
    op.create_index("ix_alert_jobs_due", "alert_jobs", ["status", "next_try_at"])
    settings = get_settings()
    app, vision = settings.app_user, settings.vision_user
    op.execute(f'REVOKE ALL ON TABLE alert_jobs FROM "{app}", "{vision}"')
    op.execute(f'GRANT SELECT, INSERT, UPDATE ON TABLE alert_jobs TO "{app}"')


def downgrade() -> None:
    op.drop_index("ix_alert_jobs_due", table_name="alert_jobs")
    op.drop_table("alert_jobs")
