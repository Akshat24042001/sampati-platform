"""alert limits (D45): incidents count repeats instead of opening new ones, Telegram jobs can be held.

A repeat of a rule inside its quiet time or over its hourly cap adds 1 to `incidents.repeats` and
sets `last_repeat_at`. A Telegram job over the hourly cap is `held`, then `summarized` once the
summary message that names it went out.

Revision ID: 0016
Revises: 0015
Create Date: 2026-12-22
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0016"
down_revision = "0015"
branch_labels = None
depends_on = None

OLD_STATUSES = "status IN ('pending', 'sent', 'failed')"
NEW_STATUSES = "status IN ('pending', 'sent', 'failed', 'held', 'summarized')"


def upgrade() -> None:
    op.add_column("incidents", sa.Column("repeats", sa.Integer(), server_default="0", nullable=False))
    op.add_column("incidents", sa.Column("last_repeat_at", sa.DateTime(timezone=True), nullable=True))
    op.drop_constraint("ck_alert_jobs_status", "alert_jobs", type_="check")
    op.create_check_constraint("ck_alert_jobs_status", "alert_jobs", NEW_STATUSES)


def downgrade() -> None:
    op.execute("UPDATE alert_jobs SET status = 'failed' WHERE status IN ('held', 'summarized')")
    op.drop_constraint("ck_alert_jobs_status", "alert_jobs", type_="check")
    op.create_check_constraint("ck_alert_jobs_status", "alert_jobs", OLD_STATUSES)
    op.drop_column("incidents", "last_repeat_at")
    op.drop_column("incidents", "repeats")
