"""Add annual_plans, quarters, goals, weekly_reviews and goal FKs

Revision ID: 0002_goals_and_weekly_review
Revises: 0001_initial_core_gtd
Create Date: 2026-12-02 23:40:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB

from alembic import op

revision: str = "0002_goals_and_weekly_review"
down_revision: str | Sequence[str] | None = "0001_initial_core_gtd"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

JSON_TYPE = JSONB().with_variant(sa.JSON(), "sqlite")


def upgrade() -> None:
    op.create_table(
        "annual_plans",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("year", sa.Integer(), nullable=False, unique=True),
        sa.Column("vision_3_5y", sa.Text(), nullable=True),
        sa.Column("retrospective", JSON_TYPE, nullable=False),
        sa.Column("money_no_object", sa.Text(), nullable=True),
        sa.Column("principles", sa.Text(), nullable=True),
        sa.Column("mission", sa.Text(), nullable=True),
        sa.Column("year_title", sa.String(length=255), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_annual_plans_year", "annual_plans", ["year"])

    op.create_table(
        "quarters",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True, nullable=False),
        sa.Column(
            "annual_plan_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("annual_plans.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("quarter_number", sa.Integer(), nullable=False),
        sa.Column("theme", sa.String(length=255), nullable=True),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("annual_plan_id", "quarter_number", name="uq_quarters_plan_number"),
    )
    op.create_index("ix_quarters_annual_plan_id", "quarters", ["annual_plan_id"])

    op.create_table(
        "goals",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True, nullable=False),
        sa.Column(
            "annual_plan_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("annual_plans.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "quarter_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("quarters.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "area_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("areas.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("title", sa.String(length=255), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("goal_type", sa.String(length=20), nullable=False, server_default="milestone"),
        sa.Column("priority_order", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("target_value", sa.Float(), nullable=True),
        sa.Column("current_value", sa.Float(), nullable=False, server_default="0"),
        sa.Column("unit", sa.String(length=64), nullable=True),
        sa.Column("deadline", sa.Date(), nullable=True),
        sa.Column("smart_actions", JSON_TYPE, nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False, server_default="active"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_goals_annual_plan_id", "goals", ["annual_plan_id"])
    op.create_index("ix_goals_quarter_id", "goals", ["quarter_id"])
    op.create_index("ix_goals_area_id", "goals", ["area_id"])
    op.create_index("ix_goals_status", "goals", ["status"])

    op.create_table(
        "weekly_reviews",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("week_start_date", sa.Date(), nullable=False, unique=True),
        sa.Column("status", sa.String(length=20), nullable=False, server_default="in_progress"),
        sa.Column("checklist_state", JSON_TYPE, nullable=False),
        sa.Column("went_well", sa.Text(), nullable=True),
        sa.Column("stop_doing", sa.Text(), nullable=True),
        sa.Column("start_doing", sa.Text(), nullable=True),
        sa.Column("weekly_goals", JSON_TYPE, nullable=False),
        sa.Column("ai_summary", sa.Text(), nullable=True),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_weekly_reviews_week_start_date", "weekly_reviews", ["week_start_date"])

    with op.batch_alter_table("projects") as batch_op:
        batch_op.create_foreign_key(
            "fk_projects_goal_id", "goals", ["goal_id"], ["id"], ondelete="SET NULL"
        )

    with op.batch_alter_table("tasks") as batch_op:
        batch_op.create_foreign_key(
            "fk_tasks_goal_id", "goals", ["goal_id"], ["id"], ondelete="SET NULL"
        )


def downgrade() -> None:
    with op.batch_alter_table("tasks") as batch_op:
        batch_op.drop_constraint("fk_tasks_goal_id", type_="foreignkey")

    with op.batch_alter_table("projects") as batch_op:
        batch_op.drop_constraint("fk_projects_goal_id", type_="foreignkey")

    op.drop_index("ix_weekly_reviews_week_start_date", table_name="weekly_reviews")
    op.drop_table("weekly_reviews")

    op.drop_index("ix_goals_status", table_name="goals")
    op.drop_index("ix_goals_area_id", table_name="goals")
    op.drop_index("ix_goals_quarter_id", table_name="goals")
    op.drop_index("ix_goals_annual_plan_id", table_name="goals")
    op.drop_table("goals")

    op.drop_index("ix_quarters_annual_plan_id", table_name="quarters")
    op.drop_table("quarters")

    op.drop_index("ix_annual_plans_year", table_name="annual_plans")
    op.drop_table("annual_plans")
