"""Add Apple Health sleep and workout sync tables

Revision ID: 0010_apple_health_sync
Revises: 0009_habit_tracker
Create Date: 2026-12-19 00:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0010_apple_health_sync"
down_revision: str | Sequence[str] | None = "0009_habit_tracker"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "health_sleep_nights",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("sleep_date", sa.Date(), nullable=False),
        sa.Column("total_sleep_minutes", sa.Float(), nullable=False),
        sa.Column("in_bed_minutes", sa.Float(), nullable=True),
        sa.Column("awake_minutes", sa.Float(), nullable=True),
        sa.Column("rem_minutes", sa.Float(), nullable=True),
        sa.Column("core_minutes", sa.Float(), nullable=True),
        sa.Column("deep_minutes", sa.Float(), nullable=True),
        sa.Column("bedtime_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("wake_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("source_name", sa.String(length=128), nullable=True),
        sa.Column("external_id", sa.String(length=255), nullable=False),
        sa.Column("synced_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index(
        "ix_health_sleep_nights_sleep_date",
        "health_sleep_nights",
        ["sleep_date"],
        unique=True,
    )

    op.create_table(
        "health_workouts",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("external_id", sa.String(length=255), nullable=False),
        sa.Column("workout_date", sa.Date(), nullable=False),
        sa.Column("activity_type", sa.String(length=64), nullable=False),
        sa.Column("activity_name", sa.String(length=128), nullable=False),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("ended_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("duration_minutes", sa.Float(), nullable=False),
        sa.Column("active_energy_kcal", sa.Float(), nullable=True),
        sa.Column("distance_meters", sa.Float(), nullable=True),
        sa.Column("avg_heart_rate", sa.Float(), nullable=True),
        sa.Column("is_indoor", sa.Boolean(), nullable=True),
        sa.Column("source_name", sa.String(length=128), nullable=True),
        sa.Column("counts_for_habits", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column(
            "matched_task_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("tasks.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("synced_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index(
        "ix_health_workouts_external_id",
        "health_workouts",
        ["external_id"],
        unique=True,
    )
    op.create_index("ix_health_workouts_workout_date", "health_workouts", ["workout_date"])
    op.create_index("ix_health_workouts_activity_type", "health_workouts", ["activity_type"])
    op.create_index("ix_health_workouts_started_at", "health_workouts", ["started_at"])
    op.create_index("ix_health_workouts_matched_task_id", "health_workouts", ["matched_task_id"])


def downgrade() -> None:
    op.drop_index("ix_health_workouts_matched_task_id", table_name="health_workouts")
    op.drop_index("ix_health_workouts_started_at", table_name="health_workouts")
    op.drop_index("ix_health_workouts_activity_type", table_name="health_workouts")
    op.drop_index("ix_health_workouts_workout_date", table_name="health_workouts")
    op.drop_index("ix_health_workouts_external_id", table_name="health_workouts")
    op.drop_table("health_workouts")

    op.drop_index("ix_health_sleep_nights_sleep_date", table_name="health_sleep_nights")
    op.drop_table("health_sleep_nights")
