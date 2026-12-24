"""Add recurring task columns to tasks

Revision ID: 0004_recurring_tasks
Revises: 0003_calendar_and_ai
Create Date: 2026-12-03 00:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB

from alembic import op

revision: str = "0004_recurring_tasks"
down_revision: str | Sequence[str] | None = "0003_calendar_and_ai"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

JSON_TYPE = JSONB().with_variant(sa.JSON(), "sqlite")


def upgrade() -> None:
    op.add_column("tasks", sa.Column("recurrence_rule", JSON_TYPE, nullable=True))
    op.add_column("tasks", sa.Column("recurrence_parent_id", sa.Uuid(as_uuid=True), nullable=True))
    op.add_column(
        "tasks",
        sa.Column(
            "recurrence_occurrence_index",
            sa.Integer(),
            nullable=False,
            server_default="1",
        ),
    )
    with op.batch_alter_table("tasks") as batch_op:
        batch_op.create_foreign_key(
            "fk_tasks_recurrence_parent_id",
            "tasks",
            ["recurrence_parent_id"],
            ["id"],
            ondelete="SET NULL",
        )
    op.create_index("ix_tasks_recurrence_parent_id", "tasks", ["recurrence_parent_id"])


def downgrade() -> None:
    op.drop_index("ix_tasks_recurrence_parent_id", table_name="tasks")
    with op.batch_alter_table("tasks") as batch_op:
        batch_op.drop_constraint("fk_tasks_recurrence_parent_id", type_="foreignkey")
    op.drop_column("tasks", "recurrence_occurrence_index")
    op.drop_column("tasks", "recurrence_parent_id")
    op.drop_column("tasks", "recurrence_rule")
