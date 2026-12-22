"""Training pictures (D48): collections, person cut-outs, marks, accuracy checks, training.manage.

Owner only. Cut-outs are unblurred (Owner decision, D48), kept on this PC, deleted after
`training.keep_days`. The backend writes collections, marks and check requests; vision reads the
collections, adds samples and answers checks. Nothing names a person.

Revision ID: 0017
Revises: 0016
Create Date: 2026-12-22
"""

from __future__ import annotations

from typing import Any

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

from backend.app.core.config import get_settings

revision = "0017"
down_revision = "0016"
branch_labels = None
depends_on = None

PERMISSION = "training.manage"
ROLES = ("Owner",)
VALUES = ("yes", "no", "unsure")
SOURCES = ("camera", "upload")
STATUSES = ("pending", "done", "failed")
TABLES = ("training_collections", "training_samples", "training_labels", "training_checks")


def _in(column: str, values: tuple[str, ...]) -> str:
    return f"{column} IN ({', '.join(repr(v) for v in values)})"


def _stamp(name: str, *, nullable: bool = False) -> sa.Column[Any]:
    default = None if nullable else sa.func.now()
    return sa.Column(name, sa.DateTime(timezone=True), server_default=default, nullable=nullable)


def upgrade() -> None:
    op.create_table(
        "training_collections",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("site_id", sa.Uuid(), nullable=False),
        sa.Column("name", sa.String(100), nullable=False),
        sa.Column("camera_id", sa.Uuid(), nullable=True),
        _stamp("starts_at", nullable=True),
        _stamp("ends_at", nullable=True),
        sa.Column("every_seconds", sa.Integer(), nullable=False),
        sa.Column("max_pictures", sa.Integer(), nullable=False),
        sa.Column("created_by", sa.String(200), nullable=False),
        _stamp("created_at"),
        sa.ForeignKeyConstraint(["site_id"], ["sites.id"], name="fk_training_collections_site_id_sites"),
        sa.ForeignKeyConstraint(
            ["camera_id"], ["cameras.id"], name="fk_training_collections_camera_id_cameras"
        ),
        sa.PrimaryKeyConstraint("id", name="pk_training_collections"),
    )
    op.create_table(
        "training_samples",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("site_id", sa.Uuid(), nullable=False),
        sa.Column("collection_id", sa.Uuid(), nullable=False),
        sa.Column("camera_id", sa.Uuid(), nullable=True),
        _stamp("taken_at"),
        sa.Column("path", sa.String(200), nullable=False),
        sa.Column("box", postgresql.JSONB(), nullable=False),
        sa.Column("zone_key", sa.Uuid(), nullable=True),
        sa.Column("source", sa.String(10), nullable=False),
        _stamp("created_at"),
        sa.CheckConstraint(_in("source", SOURCES), name="ck_training_samples_source"),
        sa.ForeignKeyConstraint(["site_id"], ["sites.id"], name="fk_training_samples_site_id_sites"),
        sa.ForeignKeyConstraint(
            ["collection_id"],
            ["training_collections.id"],
            name="fk_training_samples_collection_id_training_collections",
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_training_samples"),
    )
    op.create_index("ix_training_samples_collection", "training_samples", ["collection_id", "taken_at"])
    op.create_index("ix_training_samples_created", "training_samples", ["site_id", "created_at"])
    op.create_table(
        "training_labels",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("sample_id", sa.Uuid(), nullable=False),
        sa.Column("item_id", sa.Uuid(), nullable=False),
        sa.Column("value", sa.String(10), nullable=False),
        sa.Column("marked_by", sa.String(200), nullable=False),
        _stamp("marked_at"),
        sa.CheckConstraint(_in("value", VALUES), name="ck_training_labels_value"),
        sa.ForeignKeyConstraint(
            ["sample_id"],
            ["training_samples.id"],
            name="fk_training_labels_sample_id_training_samples",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["item_id"], ["ppe_items.id"], name="fk_training_labels_item_id_ppe_items", ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("id", name="pk_training_labels"),
        sa.UniqueConstraint("sample_id", "item_id", name="uq_training_labels_sample_id"),
    )
    op.create_table(
        "training_checks",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("site_id", sa.Uuid(), nullable=False),
        sa.Column("status", sa.String(10), nullable=False),
        sa.Column("message", sa.Text(), nullable=True),
        sa.Column("result", postgresql.JSONB(), nullable=True),
        sa.Column("created_by", sa.String(200), nullable=False),
        _stamp("created_at"),
        _stamp("finished_at", nullable=True),
        sa.CheckConstraint(_in("status", STATUSES), name="ck_training_checks_status"),
        sa.ForeignKeyConstraint(["site_id"], ["sites.id"], name="fk_training_checks_site_id_sites"),
        sa.PrimaryKeyConstraint("id", name="pk_training_checks"),
    )
    settings = get_settings()
    app, vision = settings.app_user, settings.vision_user
    for table in TABLES:
        op.execute(f'REVOKE ALL ON TABLE {table} FROM "{app}", "{vision}"')
        op.execute(f'GRANT SELECT, INSERT, UPDATE, DELETE ON TABLE {table} TO "{app}"')
    op.execute(f'GRANT SELECT ON TABLE training_collections, training_labels TO "{vision}"')
    op.execute(f'GRANT SELECT, INSERT ON TABLE training_samples TO "{vision}"')
    op.execute(f'GRANT SELECT, UPDATE ON TABLE training_checks TO "{vision}"')
    names = ", ".join(f"'{r}'" for r in ROLES)
    op.execute(
        "INSERT INTO role_permissions (role_id, permission) "
        f"SELECT id, '{PERMISSION}' FROM roles WHERE name IN ({names}) "
        "ON CONFLICT DO NOTHING"
    )


def downgrade() -> None:
    op.execute(f"DELETE FROM role_permissions WHERE permission = '{PERMISSION}'")
    op.drop_table("training_checks")
    op.drop_table("training_labels")
    op.drop_index("ix_training_samples_created", table_name="training_samples")
    op.drop_index("ix_training_samples_collection", table_name="training_samples")
    op.drop_table("training_samples")
    op.drop_table("training_collections")
