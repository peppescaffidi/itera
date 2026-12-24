"""Add calendar_connections, calendar_events_cache, app_settings, ai_messages

Revision ID: 0003_calendar_and_ai
Revises: 0002_goals_and_weekly_review
Create Date: 2026-12-03 00:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB

from alembic import op

revision: str = "0003_calendar_and_ai"
down_revision: str | Sequence[str] | None = "0002_goals_and_weekly_review"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

JSON_TYPE = JSONB().with_variant(sa.JSON(), "sqlite")


def upgrade() -> None:
    op.create_table(
        "calendar_connections",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("provider", sa.String(length=32), nullable=False, unique=True),
        sa.Column("email", sa.String(length=255), nullable=True),
        sa.Column("encrypted_access_token", sa.Text(), nullable=False),
        sa.Column("encrypted_refresh_token", sa.Text(), nullable=True),
        sa.Column("token_expiry", sa.DateTime(timezone=True), nullable=True),
        sa.Column("selected_calendar_ids", JSON_TYPE, nullable=False),
        sa.Column("available_calendars", JSON_TYPE, nullable=False),
        sa.Column("last_synced_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )

    op.create_table(
        "calendar_events_cache",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True, nullable=False),
        sa.Column(
            "connection_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("calendar_connections.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("external_event_id", sa.String(length=255), nullable=False),
        sa.Column("calendar_id", sa.String(length=255), nullable=False),
        sa.Column("title", sa.String(length=500), nullable=False),
        sa.Column("start_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("end_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("is_all_day", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("location", sa.String(length=500), nullable=True),
        sa.Column("status", sa.String(length=32), nullable=False, server_default="confirmed"),
        sa.UniqueConstraint(
            "connection_id",
            "calendar_id",
            "external_event_id",
            name="uq_calendar_events_ext",
        ),
    )
    op.create_index(
        "ix_calendar_events_cache_connection_id", "calendar_events_cache", ["connection_id"]
    )
    op.create_index("ix_calendar_events_cache_start_at", "calendar_events_cache", ["start_at"])

    op.create_table(
        "app_settings",
        sa.Column("key", sa.String(length=100), primary_key=True, nullable=False),
        sa.Column("value", JSON_TYPE, nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )

    op.create_table(
        "ai_messages",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("session_id", sa.String(length=64), nullable=False, server_default="default"),
        sa.Column("context_type", sa.String(length=32), nullable=False, server_default="chat"),
        sa.Column("role", sa.String(length=16), nullable=False),
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column("metadata_json", JSON_TYPE, nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_ai_messages_session_id", "ai_messages", ["session_id"])


def downgrade() -> None:
    op.drop_index("ix_ai_messages_session_id", table_name="ai_messages")
    op.drop_table("ai_messages")

    op.drop_table("app_settings")

    op.drop_index("ix_calendar_events_cache_start_at", table_name="calendar_events_cache")
    op.drop_index("ix_calendar_events_cache_connection_id", table_name="calendar_events_cache")
    op.drop_table("calendar_events_cache")

    op.drop_table("calendar_connections")
