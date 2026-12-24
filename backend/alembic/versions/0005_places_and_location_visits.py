"""Add places, location_visits, and task location columns

Revision ID: 0005_places_and_location_visits
Revises: 0004_recurring_tasks
Create Date: 2026-12-14 00:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0005_places_and_location_visits"
down_revision: str | Sequence[str] | None = "0004_recurring_tasks"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "places",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("name", sa.String(length=200), nullable=False),
        sa.Column("slug", sa.String(length=100), nullable=False, unique=True),
        sa.Column("address", sa.String(length=500), nullable=True),
        sa.Column("latitude", sa.Float(), nullable=False),
        sa.Column("longitude", sa.Float(), nullable=False),
        sa.Column("radius_meters", sa.Integer(), nullable=False, server_default="150"),
        sa.Column("monogram", sa.String(length=2), nullable=False),
        sa.Column("color", sa.String(length=20), nullable=True),
        sa.Column(
            "area_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("areas.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("external_place_id", sa.String(length=255), nullable=True),
        sa.Column("is_archived", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_places_area_id", "places", ["area_id"])

    op.add_column("tasks", sa.Column("place_id", sa.Uuid(as_uuid=True), nullable=True))
    op.add_column("tasks", sa.Column("location_name", sa.String(length=200), nullable=True))
    op.add_column("tasks", sa.Column("location_address", sa.String(length=500), nullable=True))
    op.add_column("tasks", sa.Column("location_lat", sa.Float(), nullable=True))
    op.add_column("tasks", sa.Column("location_lng", sa.Float(), nullable=True))
    op.add_column("tasks", sa.Column("location_radius_meters", sa.Integer(), nullable=True))
    op.add_column("tasks", sa.Column("location_monogram", sa.String(length=2), nullable=True))
    with op.batch_alter_table("tasks") as batch_op:
        batch_op.create_foreign_key(
            "fk_tasks_place_id",
            "places",
            ["place_id"],
            ["id"],
            ondelete="SET NULL",
        )
    op.create_index("ix_tasks_place_id", "tasks", ["place_id"])

    op.create_table(
        "location_visits",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True, nullable=False),
        sa.Column(
            "task_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("tasks.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "place_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("places.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("location_label", sa.String(length=200), nullable=False),
        sa.Column("latitude", sa.Float(), nullable=False),
        sa.Column("longitude", sa.Float(), nullable=False),
        sa.Column("source", sa.String(length=30), nullable=False),
        sa.Column("arrived_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("departed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("dwell_seconds", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("min_distance_meters", sa.Float(), nullable=True),
        sa.Column("status", sa.String(length=20), nullable=False, server_default="pending"),
        sa.Column("resolved_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "followup_task_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("tasks.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_location_visits_task_id", "location_visits", ["task_id"])
    op.create_index("ix_location_visits_place_id", "location_visits", ["place_id"])
    op.create_index("ix_location_visits_status", "location_visits", ["status"])


def downgrade() -> None:
    op.drop_index("ix_location_visits_status", table_name="location_visits")
    op.drop_index("ix_location_visits_place_id", table_name="location_visits")
    op.drop_index("ix_location_visits_task_id", table_name="location_visits")
    op.drop_table("location_visits")

    op.drop_index("ix_tasks_place_id", table_name="tasks")
    with op.batch_alter_table("tasks") as batch_op:
        batch_op.drop_constraint("fk_tasks_place_id", type_="foreignkey")
    op.drop_column("tasks", "location_monogram")
    op.drop_column("tasks", "location_radius_meters")
    op.drop_column("tasks", "location_lng")
    op.drop_column("tasks", "location_lat")
    op.drop_column("tasks", "location_address")
    op.drop_column("tasks", "location_name")
    op.drop_column("tasks", "place_id")

    op.drop_index("ix_places_area_id", table_name="places")
    op.drop_table("places")
