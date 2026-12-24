"""Local user scoping and per-user constraints for Core tables

Revision ID: 0012_local_user_scoping
Revises: 0011_wiki_and_activity_logs
Create Date: 2026-12-24 00:00:00.000000

"""

from __future__ import annotations

import hashlib
import json
import os
import uuid
from collections.abc import Sequence
from datetime import UTC, datetime

import sqlalchemy as sa

from alembic import op
from app.core.crypto import decrypt_secret, mask_secret

revision: str = "0012_local_user_scoping"
down_revision: str | Sequence[str] | None = "0011_wiki_and_activity_logs"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

CORE_TENANT_TABLES: tuple[str, ...] = (
    # Core GTD
    "areas",
    "projects",
    "tasks",
    "annual_plans",
    "quarters",
    "goals",
    "weekly_reviews",
    # Habits & Health
    "habits",
    "habit_logs",
    "health_sleep_nights",
    "health_workouts",
    # Leisure, Places & Locations
    "leisure_items",
    "places",
    "location_visits",
    # Integrations & Settings
    "calendar_connections",
    "calendar_events_cache",
    "media_connections",
    "app_settings",
    "ai_messages",
    # MCP
    "mcp_oauth_codes",
    "mcp_tokens",
    # Wiki & Activity
    "wiki_notes",
    "wiki_entity_links",
    "activity_logs",
)

CORE_UNIQUE_REPLACEMENTS: dict[str, list[tuple[tuple[str, ...], str, tuple[str, ...]]]] = {
    "areas": [
        (("name",), "uq_areas_user_name", ("user_id", "name")),
        (("slug",), "uq_areas_user_slug", ("user_id", "slug")),
    ],
    "annual_plans": [
        (("year",), "uq_annual_plans_user_year", ("user_id", "year")),
    ],
    "weekly_reviews": [
        (("week_start_date",), "uq_weekly_reviews_user_week_start", ("user_id", "week_start_date")),
    ],
    "places": [
        (("slug",), "uq_places_user_slug", ("user_id", "slug")),
    ],
    "health_sleep_nights": [
        (("sleep_date",), "uq_health_sleep_nights_user_date", ("user_id", "sleep_date")),
    ],
    "health_workouts": [
        (("external_id",), "uq_health_workouts_user_ext_id", ("user_id", "external_id")),
    ],
    "leisure_items": [
        (
            ("source", "external_id"),
            "uq_leisure_items_user_source_external_id",
            ("user_id", "source", "external_id"),
        ),
    ],
    "calendar_connections": [
        (("provider",), "uq_calendar_connections_user_provider", ("user_id", "provider")),
    ],
    "media_connections": [
        (("provider",), "uq_media_connections_user_provider", ("user_id", "provider")),
    ],
    "wiki_notes": [
        (("path",), "uq_wiki_notes_user_path", ("user_id", "path")),
        (("daily_date",), "uq_wiki_notes_user_daily_date", ("user_id", "daily_date")),
    ],
}


def _has_existing_data(conn: sa.Connection) -> bool:
    for table in ("areas", "tasks", "projects", "app_settings", "wiki_notes"):
        count = conn.execute(sa.text(f"SELECT COUNT(*) FROM {table}")).scalar() or 0
        if count > 0:
            return True
    return False


def _drop_global_uniques_in_batch(
    conn: sa.Connection, table_name: str, col_sets: list[tuple[str, ...]]
) -> None:
    insp = sa.inspect(conn)
    existing_uqs = insp.get_unique_constraints(table_name)
    target_sets = {frozenset(cols) for cols in col_sets}

    uq_names_to_drop: list[str] = []
    for uq in existing_uqs:
        cols = uq["column_names"]
        if frozenset(cols) in target_sets:
            uq_names_to_drop.append(uq.get("name") or f"uq_{table_name}_{cols[0]}")

    if uq_names_to_drop:
        with op.batch_alter_table(
            table_name,
            naming_convention={"uq": "uq_%(table_name)s_%(column_0_name)s"},
        ) as batch_op:
            for name in uq_names_to_drop:
                batch_op.drop_constraint(name, type_="unique")

    remaining_idxs = sa.inspect(conn).get_indexes(table_name)
    for idx in remaining_idxs:
        name = idx.get("name")
        if (
            idx.get("unique")
            and frozenset(idx["column_names"]) in target_sets
            and name
            and not name.startswith("sqlite_autoindex_")
        ):
            op.drop_index(name, table_name=table_name)


def _migrate_webhook_tokens(conn: sa.Connection, owner_id: uuid.UUID) -> None:
    now = datetime.now(UTC)
    for setting_key, purpose in (
        ("location_settings", "owntracks"),
        ("podcast_sync_settings", "apple_podcasts"),
    ):
        row = conn.execute(
            sa.text("SELECT value FROM app_settings WHERE key = :k"),
            {"k": setting_key},
        ).fetchone()
        if not row or not row[0]:
            continue
        raw_val = row[0]
        if isinstance(raw_val, str):
            try:
                raw_val = json.loads(raw_val)
            except ValueError:
                continue
        if not isinstance(raw_val, dict):
            continue
        encrypted = raw_val.get("webhook_token_encrypted")
        if not encrypted:
            continue
        try:
            plaintext = decrypt_secret(str(encrypted))
        except Exception:
            continue
        if not plaintext:
            continue
        token_hash = hashlib.sha256(plaintext.encode("utf-8")).hexdigest()
        conn.execute(
            sa.text(
                "INSERT INTO user_webhook_tokens (token_hash, user_id, purpose, token_prefix, created_at) "
                "VALUES (:th, :uid, :purpose, :prefix, :created_at) "
                "ON CONFLICT (token_hash) DO NOTHING"
            ).bindparams(sa.bindparam("uid", type_=sa.Uuid(as_uuid=True))),
            {
                "th": token_hash,
                "uid": owner_id,
                "purpose": purpose,
                "prefix": mask_secret(plaintext),
                "created_at": now,
            },
        )


def upgrade() -> None:
    conn = op.get_bind()
    is_postgres = conn.dialect.name == "postgresql"
    insp = sa.inspect(conn)
    existing_tables = set(insp.get_table_names())

    if "users" not in existing_tables:
        op.create_table(
            "users",
            sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True, nullable=False),
            sa.Column("email", sa.String(length=320), nullable=False),
            sa.Column("display_name", sa.String(length=200), nullable=True),
            sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("last_login_at", sa.DateTime(timezone=True), nullable=True),
            sa.UniqueConstraint("email", name="uq_users_email"),
        )
        op.create_index("ix_users_email", "users", ["email"], unique=True)

    if "user_webhook_tokens" not in existing_tables:
        op.create_table(
            "user_webhook_tokens",
            sa.Column("token_hash", sa.String(length=128), primary_key=True, nullable=False),
            sa.Column(
                "user_id",
                sa.Uuid(as_uuid=True),
                sa.ForeignKey("users.id", ondelete="CASCADE"),
                nullable=False,
            ),
            sa.Column("purpose", sa.String(length=32), nullable=False),
            sa.Column("token_prefix", sa.String(length=24), nullable=False),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("rotated_at", sa.DateTime(timezone=True), nullable=True),
        )
        op.create_index("ix_user_webhook_tokens_user_id", "user_webhook_tokens", ["user_id"])
        op.create_index("ix_user_webhook_tokens_purpose", "user_webhook_tokens", ["purpose"])

    owner_id: uuid.UUID | None = None
    existing_owner = conn.execute(sa.text("SELECT id FROM users LIMIT 1")).fetchone()
    if existing_owner is not None:
        raw_id = existing_owner[0]
        owner_id = raw_id if isinstance(raw_id, uuid.UUID) else uuid.UUID(str(raw_id))
    elif _has_existing_data(conn):
        owner_id = uuid.uuid4()
        now = datetime.now(UTC)
        owner_email = os.environ.get("INITIAL_OWNER_EMAIL", "").strip().lower() or "dev@local"
        conn.execute(
            sa.text(
                "INSERT INTO users (id, email, display_name, is_active, created_at) "
                "VALUES (:id, :email, :display_name, :active, :created_at)"
            ).bindparams(sa.bindparam("id", type_=sa.Uuid(as_uuid=True))),
            {
                "id": owner_id,
                "email": owner_email,
                "display_name": "Local User" if owner_email == "dev@local" else None,
                "active": True,
                "created_at": now,
            },
        )
        _migrate_webhook_tokens(conn, owner_id)

    # Drop old FK & unique constraint from wiki_entity_links -> wiki_notes.path before altering wiki_notes uniques
    insp = sa.inspect(conn)
    fk_names = [
        fk["name"]
        for fk in insp.get_foreign_keys("wiki_entity_links")
        if fk.get("referred_table") == "wiki_notes" and fk.get("name")
    ]
    uq_names = [
        uq["name"]
        for uq in insp.get_unique_constraints("wiki_entity_links")
        if uq.get("name") == "uq_wiki_entity_links_note_entity"
        and "user_id" not in (uq.get("column_names") or [])
    ]
    if fk_names or uq_names:
        with op.batch_alter_table("wiki_entity_links") as batch_op:
            for fk_name in fk_names:
                if fk_name != "fk_wiki_entity_links_user_note_path":
                    batch_op.drop_constraint(fk_name, type_="foreignkey")
            for uq_name in uq_names:
                batch_op.drop_constraint(uq_name, type_="unique")

    for table in CORE_TENANT_TABLES:
        if table == "app_settings":
            continue
        cols = {c["name"] for c in sa.inspect(conn).get_columns(table)}
        if "user_id" in cols:
            continue

        op.add_column(table, sa.Column("user_id", sa.Uuid(as_uuid=True), nullable=True))
        if owner_id is not None:
            conn.execute(
                sa.text(f"UPDATE {table} SET user_id = :uid WHERE user_id IS NULL").bindparams(
                    sa.bindparam("uid", type_=sa.Uuid(as_uuid=True))
                ),
                {"uid": owner_id},
            )

        if table in CORE_UNIQUE_REPLACEMENTS:
            _drop_global_uniques_in_batch(
                conn, table, [item[0] for item in CORE_UNIQUE_REPLACEMENTS[table]]
            )

        with op.batch_alter_table(table) as batch_op:
            batch_op.alter_column("user_id", existing_type=sa.Uuid(as_uuid=True), nullable=False)
            batch_op.create_foreign_key(
                f"fk_{table}_user_id", "users", ["user_id"], ["id"], ondelete="CASCADE"
            )
            batch_op.create_index(f"ix_{table}_user_id", ["user_id"], unique=False)
            if table in CORE_UNIQUE_REPLACEMENTS:
                for _old_cols, new_name, new_cols in CORE_UNIQUE_REPLACEMENTS[table]:
                    batch_op.create_unique_constraint(new_name, list(new_cols))

    insp = sa.inspect(conn)
    existing_wiki_fks = {fk["name"] for fk in insp.get_foreign_keys("wiki_entity_links") if fk.get("name")}
    existing_wiki_uqs = {uq["name"] for uq in insp.get_unique_constraints("wiki_entity_links") if uq.get("name")}
    if (
        "fk_wiki_entity_links_user_note_path" not in existing_wiki_fks
        or "uq_wiki_entity_links_note_entity" not in existing_wiki_uqs
    ):
        with op.batch_alter_table("wiki_entity_links") as batch_op:
            if "fk_wiki_entity_links_user_note_path" not in existing_wiki_fks:
                batch_op.create_foreign_key(
                    "fk_wiki_entity_links_user_note_path",
                    "wiki_notes",
                    ["user_id", "note_path"],
                    ["user_id", "path"],
                    ondelete="CASCADE",
                    onupdate="CASCADE",
                )
            if "uq_wiki_entity_links_note_entity" not in existing_wiki_uqs:
                batch_op.create_unique_constraint(
                    "uq_wiki_entity_links_note_entity",
                    ["user_id", "note_path", "entity_type", "entity_id"],
                )

    app_settings_cols = {c["name"] for c in sa.inspect(conn).get_columns("app_settings")}
    if "user_id" not in app_settings_cols:
        op.add_column("app_settings", sa.Column("user_id", sa.Uuid(as_uuid=True), nullable=True))
        if owner_id is not None:
            conn.execute(
                sa.text("UPDATE app_settings SET user_id = :uid WHERE user_id IS NULL").bindparams(
                    sa.bindparam("uid", type_=sa.Uuid(as_uuid=True))
                ),
                {"uid": owner_id},
            )
        if is_postgres:
            pk = sa.inspect(conn).get_pk_constraint("app_settings")
            if pk and pk.get("name"):
                op.drop_constraint(pk["name"], "app_settings", type_="primary")

        with op.batch_alter_table("app_settings") as batch_op:
            batch_op.alter_column("user_id", existing_type=sa.Uuid(as_uuid=True), nullable=False)
            batch_op.create_primary_key("pk_app_settings", ["user_id", "key"])
            batch_op.create_foreign_key(
                "fk_app_settings_user_id", "users", ["user_id"], ["id"], ondelete="CASCADE"
            )
            batch_op.create_index("ix_app_settings_user_id", ["user_id"], unique=False)


_DOWNGRADE_UNIQUE_INDEXES: dict[str, dict[tuple[str, ...], str]] = {
    "annual_plans": {("year",): "ix_annual_plans_year"},
    "weekly_reviews": {("week_start_date",): "ix_weekly_reviews_week_start_date"},
    "health_sleep_nights": {("sleep_date",): "ix_health_sleep_nights_sleep_date"},
    "health_workouts": {("external_id",): "ix_health_workouts_external_id"},
    "wiki_notes": {
        ("path",): "ix_wiki_notes_path",
        ("daily_date",): "ix_wiki_notes_daily_date",
    },
}


def downgrade() -> None:
    conn = op.get_bind()

    with op.batch_alter_table("app_settings") as batch_op:
        batch_op.drop_index("ix_app_settings_user_id")
        batch_op.drop_constraint("fk_app_settings_user_id", type_="foreignkey")
        batch_op.drop_constraint("pk_app_settings", type_="primary")
        batch_op.create_primary_key("pk_app_settings", ["key"])
        batch_op.drop_column("user_id")

    with op.batch_alter_table("wiki_entity_links") as batch_op:
        batch_op.drop_constraint("uq_wiki_entity_links_note_entity", type_="unique")
        batch_op.drop_constraint("fk_wiki_entity_links_user_note_path", type_="foreignkey")

    for table in reversed(CORE_TENANT_TABLES):
        if table == "app_settings":
            continue
        existing_idx_names = {
            idx["name"] for idx in sa.inspect(conn).get_indexes(table) if idx.get("name")
        }
        with op.batch_alter_table(table) as batch_op:
            if table in CORE_UNIQUE_REPLACEMENTS:
                for old_cols, new_name, _new_cols in CORE_UNIQUE_REPLACEMENTS[table]:
                    batch_op.drop_constraint(new_name, type_="unique")
                    idx_name = _DOWNGRADE_UNIQUE_INDEXES.get(table, {}).get(old_cols)
                    if idx_name:
                        if idx_name in existing_idx_names:
                            batch_op.drop_index(idx_name)
                        batch_op.create_index(idx_name, list(old_cols), unique=True)
                    else:
                        batch_op.create_unique_constraint(
                            f"uq_{table}_{'_'.join(old_cols)}", list(old_cols)
                        )
            batch_op.drop_index(f"ix_{table}_user_id")
            batch_op.drop_constraint(f"fk_{table}_user_id", type_="foreignkey")
            batch_op.drop_column("user_id")

    with op.batch_alter_table("wiki_entity_links") as batch_op:
        batch_op.create_foreign_key(
            "fk_wiki_entity_links_note_path",
            "wiki_notes",
            ["note_path"],
            ["path"],
            ondelete="CASCADE",
            onupdate="CASCADE",
        )
        batch_op.create_unique_constraint(
            "uq_wiki_entity_links_note_entity",
            ["note_path", "entity_type", "entity_id"],
        )

    op.drop_index("ix_user_webhook_tokens_purpose", table_name="user_webhook_tokens")
    op.drop_index("ix_user_webhook_tokens_user_id", table_name="user_webhook_tokens")
    op.drop_table("user_webhook_tokens")
    op.drop_index("ix_users_email", table_name="users")
    op.drop_table("users")
