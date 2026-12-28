"""Add expected_outcome and outcome_notes columns to goals

Revision ID: 0013_goal_outcome_fields
Revises: 0012_local_user_scoping
Create Date: 2026-12-28 00:00:00.000000

"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0013_goal_outcome_fields"
down_revision: str | Sequence[str] | None = "0012_local_user_scoping"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("goals", sa.Column("expected_outcome", sa.Text(), nullable=True))
    op.add_column("goals", sa.Column("outcome_notes", sa.Text(), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table("goals") as batch_op:
        batch_op.drop_column("outcome_notes")
        batch_op.drop_column("expected_outcome")
