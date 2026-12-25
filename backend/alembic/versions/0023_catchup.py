"""Catch-up after Sampati was off (D53).

incidents.found_late: found later in saved video. catchup_jobs: one row per camera and gap; vision writes
it, the backend reads it and marks when the summary was told.

Revision ID: 0023
Revises: 0022
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

from backend.app.core.config import get_settings

revision: str = "0023"
down_revision: str | None = "0022"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def _stamp(name: str, *, nullable: bool) -> sa.Column[object]:
    return sa.Column(name, sa.DateTime(timezone=True), nullable=nullable)


def upgrade() -> None:
    op.add_column(
        "incidents", sa.Column("found_late", sa.Boolean(), nullable=False, server_default=sa.text("false"))
    )
    op.create_table(
        "catchup_jobs",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("site_id", sa.Uuid(), nullable=False),
        sa.Column("camera_id", sa.Uuid(), nullable=False),
        _stamp("gap_start", nullable=False),
        _stamp("gap_end", nullable=False),
        _stamp("done_to", nullable=False),
        sa.Column("status", sa.String(length=10), nullable=False, server_default="pending"),
        sa.Column("no_video_seconds", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("found", sa.Integer(), nullable=False, server_default="0"),
        _stamp("finished_at", nullable=True),
        _stamp("told_at", nullable=True),
        sa.CheckConstraint(
            "status IN ('pending', 'running', 'done', 'failed')", name="ck_catchup_jobs_status"
        ),
        sa.ForeignKeyConstraint(["site_id"], ["sites.id"], name="fk_catchup_jobs_site_id_sites"),
        sa.PrimaryKeyConstraint("id", name="pk_catchup_jobs"),
        sa.UniqueConstraint("camera_id", "gap_start", name="uq_catchup_jobs_camera_id"),
    )
    op.create_index("ix_catchup_jobs_status", "catchup_jobs", ["status"])
    settings = get_settings()
    app, vision = settings.app_user, settings.vision_user
    op.execute(f'REVOKE ALL ON TABLE catchup_jobs FROM "{app}", "{vision}"')
    op.execute(f'GRANT SELECT, UPDATE ON TABLE catchup_jobs TO "{app}"')
    op.execute(f'GRANT SELECT, INSERT, UPDATE ON TABLE catchup_jobs TO "{vision}"')


def downgrade() -> None:
    op.drop_table("catchup_jobs")
    op.drop_column("incidents", "found_late")
