"""catchup_jobs.resume: rule timers and open alerts at the saved point, so a restart carries on in the
middle of an alert that lasts for hours (D53).

Revision ID: 0024
Revises: 0023
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision: str = "0024"
down_revision: str | None = "0023"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("catchup_jobs", sa.Column("resume", JSONB(), nullable=True))


def downgrade() -> None:
    op.drop_column("catchup_jobs", "resume")
