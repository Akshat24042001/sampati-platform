"""Alert times and picture strip (A-10, A-11).

incidents.condition_ended_at and condition_end_reason: when the condition stopped, and why
(`cleared`, or `unknown` when the camera could not see). Null while it is still going, and on old rows.
incident_media.position and taken_at: the order and frame time of each strip picture.

Revision ID: 0022
Revises: 0021
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0022"
down_revision: str | None = "0021"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("incidents", sa.Column("condition_ended_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("incidents", sa.Column("condition_end_reason", sa.String(length=20), nullable=True))
    op.create_check_constraint(
        "ck_incidents_condition_end_reason",
        "incidents",
        "condition_end_reason IN ('cleared', 'unknown')",
    )
    op.add_column("incident_media", sa.Column("position", sa.Integer(), nullable=True))
    op.add_column("incident_media", sa.Column("taken_at", sa.DateTime(timezone=True), nullable=True))


def downgrade() -> None:
    op.drop_column("incident_media", "taken_at")
    op.drop_column("incident_media", "position")
    op.drop_constraint("ck_incidents_condition_end_reason", "incidents", type_="check")
    op.drop_column("incidents", "condition_end_reason")
    op.drop_column("incidents", "condition_ended_at")
