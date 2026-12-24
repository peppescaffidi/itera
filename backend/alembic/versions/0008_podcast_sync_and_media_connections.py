"""Add podcast sync fields on leisure_items and media_connections table

Revision ID: 0008_podcast_sync_media
Revises: 0007_mcp_auth_tables
Create Date: 2026-12-17 00:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB

from alembic import op

revision: str = "0008_podcast_sync_media"
down_revision: str | Sequence[str] | None = "0007_mcp_auth_tables"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

JSON_TYPE = JSONB().with_variant(sa.JSON(), "sqlite")


def upgrade() -> None:
    with op.batch_alter_table("leisure_items", schema=None) as batch_op:
        batch_op.add_column(
            sa.Column("source", sa.String(length=32), nullable=False, server_default="manual")
        )
        batch_op.add_column(sa.Column("external_id", sa.String(length=255), nullable=True))
        batch_op.add_column(sa.Column("show_title", sa.String(length=300), nullable=True))
        batch_op.add_column(sa.Column("external_metadata", JSON_TYPE, nullable=True))
        batch_op.create_index("ix_leisure_items_source", ["source"])
        batch_op.create_index("ix_leisure_items_external_id", ["external_id"])
        batch_op.create_index("ix_leisure_items_show_title", ["show_title"])
        batch_op.create_unique_constraint(
            "uq_leisure_items_source_external_id",
            ["source", "external_id"],
        )

    op.create_table(
        "media_connections",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("provider", sa.String(length=32), nullable=False, unique=True),
        sa.Column("account_id", sa.String(length=255), nullable=True),
        sa.Column("display_name", sa.String(length=255), nullable=True),
        sa.Column("email", sa.String(length=255), nullable=True),
        sa.Column("scopes", JSON_TYPE, nullable=False),
        sa.Column("encrypted_access_token", sa.Text(), nullable=False),
        sa.Column("encrypted_refresh_token", sa.Text(), nullable=True),
        sa.Column("token_expiry", sa.DateTime(timezone=True), nullable=True),
        sa.Column("settings_json", JSON_TYPE, nullable=False),
        sa.Column("last_synced_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_sync_status", sa.String(length=32), nullable=True),
        sa.Column("last_sync_error", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )


def downgrade() -> None:
    op.drop_table("media_connections")

    with op.batch_alter_table("leisure_items", schema=None) as batch_op:
        batch_op.drop_constraint("uq_leisure_items_source_external_id", type_="unique")
        batch_op.drop_index("ix_leisure_items_show_title")
        batch_op.drop_index("ix_leisure_items_external_id")
        batch_op.drop_index("ix_leisure_items_source")
        batch_op.drop_column("external_metadata")
        batch_op.drop_column("show_title")
        batch_op.drop_column("external_id")
        batch_op.drop_column("source")
