"""Add 4-phase goal setting framework columns to annual_plans, quarters, and goals

Revision ID: 0014_goal_setting_framework
Revises: 0013_goal_outcome_fields
Create Date: 2026-12-29 21:40:00.000000

"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB

from alembic import op

revision: str = "0014_goal_setting_framework"
down_revision: str | Sequence[str] | None = "0013_goal_outcome_fields"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

JSON_TYPE = JSONB().with_variant(sa.JSON(), "sqlite")


def upgrade() -> None:
    with op.batch_alter_table("annual_plans") as batch_op:
        batch_op.add_column(
            sa.Column("wishes", JSON_TYPE, nullable=False, server_default=sa.text("'[]'"))
        )
        batch_op.add_column(
            sa.Column(
                "retrospective_areas",
                JSON_TYPE,
                nullable=False,
                server_default=sa.text("'{}'"),
            )
        )
        batch_op.add_column(
            sa.Column("top_lessons", JSON_TYPE, nullable=False, server_default=sa.text("'[]'"))
        )
        batch_op.add_column(
            sa.Column("obstacles", JSON_TYPE, nullable=False, server_default=sa.text("'[]'"))
        )
        batch_op.add_column(
            sa.Column("anti_failure_rule", JSON_TYPE, nullable=True)
        )
        batch_op.add_column(
            sa.Column("principles_list", JSON_TYPE, nullable=False, server_default=sa.text("'[]'"))
        )
        batch_op.add_column(
            sa.Column("non_negotiables", JSON_TYPE, nullable=False, server_default=sa.text("'[]'"))
        )
        batch_op.add_column(
            sa.Column("guidelines", JSON_TYPE, nullable=False, server_default=sa.text("'{}'"))
        )

    with op.batch_alter_table("quarters") as batch_op:
        batch_op.add_column(
            sa.Column("primary_goal_id", sa.Uuid(as_uuid=True), nullable=True)
        )
        batch_op.create_foreign_key(
            "fk_quarters_primary_goal_id",
            "goals",
            ["primary_goal_id"],
            ["id"],
            ondelete="SET NULL",
        )
        batch_op.add_column(
            sa.Column("micro_goals", JSON_TYPE, nullable=False, server_default=sa.text("'[]'"))
        )
        batch_op.add_column(sa.Column("weekly_hours_budget", sa.Float(), nullable=True))
        batch_op.add_column(sa.Column("review_date", sa.Date(), nullable=True))
        batch_op.add_column(sa.Column("quarterly_review", JSON_TYPE, nullable=True))

    with op.batch_alter_table("goals") as batch_op:
        batch_op.add_column(
            sa.Column("is_domino", sa.Boolean(), nullable=False, server_default=sa.false())
        )


def downgrade() -> None:
    with op.batch_alter_table("goals") as batch_op:
        batch_op.drop_column("is_domino")

    with op.batch_alter_table("quarters") as batch_op:
        batch_op.drop_column("quarterly_review")
        batch_op.drop_column("review_date")
        batch_op.drop_column("weekly_hours_budget")
        batch_op.drop_column("micro_goals")
        batch_op.drop_constraint("fk_quarters_primary_goal_id", type_="foreignkey")
        batch_op.drop_column("primary_goal_id")

    with op.batch_alter_table("annual_plans") as batch_op:
        batch_op.drop_column("guidelines")
        batch_op.drop_column("non_negotiables")
        batch_op.drop_column("principles_list")
        batch_op.drop_column("anti_failure_rule")
        batch_op.drop_column("obstacles")
        batch_op.drop_column("top_lessons")
        batch_op.drop_column("retrospective_areas")
        batch_op.drop_column("wishes")
