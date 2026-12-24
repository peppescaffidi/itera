"""Add MCP OAuth 2.1 and PAT auth tables

Revision ID: 0007_mcp_auth_tables
Revises: 0006_leisure_items
Create Date: 2026-12-16 01:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB

from alembic import op

revision: str = "0007_mcp_auth_tables"
down_revision: str | Sequence[str] | None = "0006_leisure_items"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

JSON_TYPE = JSONB().with_variant(sa.JSON(), "sqlite")


def upgrade() -> None:
    op.create_table(
        "mcp_oauth_clients",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("client_id", sa.String(length=120), nullable=False),
        sa.Column("client_secret_hash", sa.String(length=128), nullable=True),
        sa.Column("client_name", sa.String(length=200), nullable=False),
        sa.Column("redirect_uris", JSON_TYPE, nullable=False),
        sa.Column("grant_types", JSON_TYPE, nullable=False),
        sa.Column(
            "token_endpoint_auth_method",
            sa.String(length=40),
            nullable=False,
            server_default="none",
        ),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index(
        "ix_mcp_oauth_clients_client_id",
        "mcp_oauth_clients",
        ["client_id"],
        unique=True,
    )

    op.create_table(
        "mcp_oauth_codes",
        sa.Column("code_hash", sa.String(length=128), primary_key=True, nullable=False),
        sa.Column(
            "client_id",
            sa.String(length=120),
            sa.ForeignKey("mcp_oauth_clients.client_id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("redirect_uri", sa.Text(), nullable=False),
        sa.Column("scope", sa.String(length=200), nullable=False, server_default="read write"),
        sa.Column("resource", sa.Text(), nullable=True),
        sa.Column("code_challenge", sa.String(length=256), nullable=False),
        sa.Column(
            "code_challenge_method", sa.String(length=16), nullable=False, server_default="S256"
        ),
        sa.Column("user_email", sa.String(length=320), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("used_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_mcp_oauth_codes_client_id", "mcp_oauth_codes", ["client_id"])

    op.create_table(
        "mcp_tokens",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("token_hash", sa.String(length=128), nullable=False),
        sa.Column("token_prefix", sa.String(length=24), nullable=False),
        sa.Column("token_type", sa.String(length=24), nullable=False),
        sa.Column("name", sa.String(length=200), nullable=False),
        sa.Column(
            "client_id",
            sa.String(length=120),
            sa.ForeignKey("mcp_oauth_clients.client_id", ondelete="CASCADE"),
            nullable=True,
        ),
        sa.Column("scope", sa.String(length=200), nullable=False, server_default="read write"),
        sa.Column("resource", sa.Text(), nullable=True),
        sa.Column("user_email", sa.String(length=320), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_used_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_mcp_tokens_token_hash", "mcp_tokens", ["token_hash"], unique=True)
    op.create_index("ix_mcp_tokens_token_type", "mcp_tokens", ["token_type"])
    op.create_index("ix_mcp_tokens_client_id", "mcp_tokens", ["client_id"])
    op.create_index("ix_mcp_tokens_expires_at", "mcp_tokens", ["expires_at"])


def downgrade() -> None:
    op.drop_index("ix_mcp_tokens_expires_at", table_name="mcp_tokens")
    op.drop_index("ix_mcp_tokens_client_id", table_name="mcp_tokens")
    op.drop_index("ix_mcp_tokens_token_type", table_name="mcp_tokens")
    op.drop_index("ix_mcp_tokens_token_hash", table_name="mcp_tokens")
    op.drop_table("mcp_tokens")

    op.drop_index("ix_mcp_oauth_codes_client_id", table_name="mcp_oauth_codes")
    op.drop_table("mcp_oauth_codes")

    op.drop_index("ix_mcp_oauth_clients_client_id", table_name="mcp_oauth_clients")
    op.drop_table("mcp_oauth_clients")
