"""Add habit tracker tables and task habit_id link

Revision ID: 0009_habit_tracker
Revises: 0008_podcast_sync_media
Create Date: 2026-12-19 00:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB

from alembic import op

revision: str = "0009_habit_tracker"
down_revision: str | Sequence[str] | None = "0008_podcast_sync_media"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

JSON_TYPE = JSONB().with_variant(sa.JSON(), "sqlite")


def upgrade() -> None:
    op.create_table(
        "habits",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("title", sa.String(length=255), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("icon", sa.String(length=64), nullable=False, server_default="flame"),
        sa.Column("color", sa.String(length=32), nullable=False, server_default="#10b981"),
        sa.Column("cadence_type", sa.String(length=20), nullable=False, server_default="daily"),
        sa.Column("target_weekdays", JSON_TYPE, nullable=True),
        sa.Column("metric_type", sa.String(length=20), nullable=False, server_default="boolean"),
        sa.Column("direction", sa.String(length=16), nullable=False, server_default="at_least"),
        sa.Column("target_value", sa.Float(), nullable=False, server_default="1.0"),
        sa.Column("unit", sa.String(length=64), nullable=True),
        sa.Column("status", sa.String(length=20), nullable=False, server_default="active"),
        sa.Column("paused_intervals", JSON_TYPE, nullable=False),
        sa.Column("freeze_allowance_per_month", sa.Integer(), nullable=False, server_default="2"),
        sa.Column("start_date", sa.Date(), nullable=False),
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
            "linked_project_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("projects.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("health_metric_key", sa.String(length=64), nullable=True),
        sa.Column("sort_order", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_habits_status", "habits", ["status"])
    op.create_index("ix_habits_area_id", "habits", ["area_id"])
    op.create_index("ix_habits_goal_id", "habits", ["goal_id"])
    op.create_index("ix_habits_linked_project_id", "habits", ["linked_project_id"])
    op.create_index("ix_habits_health_metric_key", "habits", ["health_metric_key"])

    op.create_table(
        "habit_logs",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True, nullable=False),
        sa.Column(
            "habit_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("habits.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("log_date", sa.Date(), nullable=False),
        sa.Column("log_type", sa.String(length=16), nullable=False, server_default="entry"),
        sa.Column("value", sa.Float(), nullable=False, server_default="1.0"),
        sa.Column("source", sa.String(length=24), nullable=False, server_default="manual"),
        sa.Column(
            "task_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("tasks.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("external_id", sa.String(length=255), nullable=True),
        sa.Column("note", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("habit_id", "task_id", name="uq_habit_logs_habit_task"),
        sa.UniqueConstraint(
            "habit_id", "source", "external_id", name="uq_habit_logs_habit_source_external_id"
        ),
    )
    op.create_index("ix_habit_logs_habit_id", "habit_logs", ["habit_id"])
    op.create_index("ix_habit_logs_log_date", "habit_logs", ["log_date"])
    op.create_index("ix_habit_logs_task_id", "habit_logs", ["task_id"])
    op.create_index("ix_habit_logs_external_id", "habit_logs", ["external_id"])
    op.create_index("ix_habit_logs_habit_date", "habit_logs", ["habit_id", "log_date"])

    with op.batch_alter_table("tasks", schema=None) as batch_op:
        batch_op.add_column(sa.Column("habit_id", sa.Uuid(as_uuid=True), nullable=True))
        batch_op.create_index("ix_tasks_habit_id", ["habit_id"])
        batch_op.create_foreign_key(
            "fk_tasks_habit_id",
            "habits",
            ["habit_id"],
            ["id"],
            ondelete="SET NULL",
        )


def downgrade() -> None:
    with op.batch_alter_table("tasks", schema=None) as batch_op:
        batch_op.drop_constraint("fk_tasks_habit_id", type_="foreignkey")
        batch_op.drop_index("ix_tasks_habit_id")
        batch_op.drop_column("habit_id")

    op.drop_index("ix_habit_logs_habit_date", table_name="habit_logs")
    op.drop_index("ix_habit_logs_external_id", table_name="habit_logs")
    op.drop_index("ix_habit_logs_task_id", table_name="habit_logs")
    op.drop_index("ix_habit_logs_log_date", table_name="habit_logs")
    op.drop_index("ix_habit_logs_habit_id", table_name="habit_logs")
    op.drop_table("habit_logs")

    op.drop_index("ix_habits_health_metric_key", table_name="habits")
    op.drop_index("ix_habits_linked_project_id", table_name="habits")
    op.drop_index("ix_habits_goal_id", table_name="habits")
    op.drop_index("ix_habits_area_id", table_name="habits")
    op.drop_index("ix_habits_status", table_name="habits")
    op.drop_table("habits")
