"""Add leisure_items table

Revision ID: 0006_leisure_items
Revises: 0005_places_and_location_visits
Create Date: 2026-12-16 00:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB

from alembic import op

revision: str = "0006_leisure_items"
down_revision: str | Sequence[str] | None = "0005_places_and_location_visits"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

JSON_TYPE = JSONB().with_variant(sa.JSON(), "sqlite")


def upgrade() -> None:
    op.create_table(
        "leisure_items",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("title", sa.String(length=500), nullable=False),
        sa.Column("category", sa.String(length=30), nullable=False),
        sa.Column("status", sa.String(length=30), nullable=False, server_default="to_consume"),
        sa.Column("creator", sa.String(length=250), nullable=True),
        sa.Column("url", sa.String(length=1000), nullable=True),
        sa.Column("energy_level", sa.String(length=20), nullable=True),
        sa.Column("estimated_minutes", sa.Integer(), nullable=True),
        sa.Column("progress_note", sa.String(length=250), nullable=True),
        sa.Column("rating", sa.Integer(), nullable=True),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("tags", JSON_TYPE, nullable=False),
        sa.Column(
            "area_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("areas.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "goal_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("goals.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "linked_task_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("tasks.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_leisure_items_category", "leisure_items", ["category"])
    op.create_index("ix_leisure_items_status", "leisure_items", ["status"])
    op.create_index("ix_leisure_items_energy_level", "leisure_items", ["energy_level"])
    op.create_index("ix_leisure_items_area_id", "leisure_items", ["area_id"])
    op.create_index("ix_leisure_items_goal_id", "leisure_items", ["goal_id"])
    op.create_index("ix_leisure_items_linked_task_id", "leisure_items", ["linked_task_id"])


def downgrade() -> None:
    op.drop_index("ix_leisure_items_linked_task_id", table_name="leisure_items")
    op.drop_index("ix_leisure_items_goal_id", table_name="leisure_items")
    op.drop_index("ix_leisure_items_area_id", table_name="leisure_items")
    op.drop_index("ix_leisure_items_energy_level", table_name="leisure_items")
    op.drop_index("ix_leisure_items_status", table_name="leisure_items")
    op.drop_index("ix_leisure_items_category", table_name="leisure_items")
    op.drop_table("leisure_items")
