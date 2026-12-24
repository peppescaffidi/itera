"""Add wiki notes, entity links, and activity logs tables

Revision ID: 0011_wiki_and_activity_logs
Revises: 0010_apple_health_sync
Create Date: 2026-12-22 00:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0011_wiki_and_activity_logs"
down_revision: str | Sequence[str] | None = "0010_apple_health_sync"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "wiki_notes",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("path", sa.String(length=500), nullable=False),
        sa.Column("title", sa.String(length=300), nullable=False),
        sa.Column("etag", sa.String(length=128), nullable=False, server_default=""),
        sa.Column("wikilinks", sa.JSON(), nullable=False),
        sa.Column("tags", sa.JSON(), nullable=False),
        sa.Column("is_daily", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("daily_date", sa.Date(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_wiki_notes_path", "wiki_notes", ["path"], unique=True)
    op.create_index("ix_wiki_notes_daily_date", "wiki_notes", ["daily_date"], unique=True)

    op.create_table(
        "wiki_entity_links",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True, nullable=False),
        sa.Column(
            "note_path",
            sa.String(length=500),
            sa.ForeignKey("wiki_notes.path", ondelete="CASCADE", onupdate="CASCADE"),
            nullable=False,
        ),
        sa.Column("entity_type", sa.String(length=20), nullable=False),
        sa.Column("entity_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint(
            "note_path",
            "entity_type",
            "entity_id",
            name="uq_wiki_entity_links_note_entity",
        ),
    )
    op.create_index("ix_wiki_entity_links_note_path", "wiki_entity_links", ["note_path"])
    op.create_index("ix_wiki_entity_links_entity_id", "wiki_entity_links", ["entity_id"])
    op.create_index(
        "ix_wiki_entity_links_entity",
        "wiki_entity_links",
        ["entity_type", "entity_id"],
    )

    op.create_table(
        "activity_logs",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("event_date", sa.Date(), nullable=False),
        sa.Column("occurred_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("event_type", sa.String(length=50), nullable=False),
        sa.Column("entity_type", sa.String(length=20), nullable=False),
        sa.Column("entity_id", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column("source", sa.String(length=20), nullable=False, server_default="web"),
        sa.Column("summary", sa.String(length=500), nullable=False),
        sa.Column("details", sa.JSON(), nullable=True),
    )
    op.create_index("ix_activity_logs_event_date", "activity_logs", ["event_date"])
    op.create_index("ix_activity_logs_occurred_at", "activity_logs", ["occurred_at"])
    op.create_index("ix_activity_logs_entity_id", "activity_logs", ["entity_id"])


def downgrade() -> None:
    op.drop_index("ix_activity_logs_entity_id", table_name="activity_logs")
    op.drop_index("ix_activity_logs_occurred_at", table_name="activity_logs")
    op.drop_index("ix_activity_logs_event_date", table_name="activity_logs")
    op.drop_table("activity_logs")

    op.drop_index("ix_wiki_entity_links_entity", table_name="wiki_entity_links")
    op.drop_index("ix_wiki_entity_links_entity_id", table_name="wiki_entity_links")
    op.drop_index("ix_wiki_entity_links_note_path", table_name="wiki_entity_links")
    op.drop_table("wiki_entity_links")

    op.drop_index("ix_wiki_notes_daily_date", table_name="wiki_notes")
    op.drop_index("ix_wiki_notes_path", table_name="wiki_notes")
    op.drop_table("wiki_notes")
