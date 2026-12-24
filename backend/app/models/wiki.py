from __future__ import annotations

import uuid
from datetime import UTC, date, datetime
from typing import Any

from sqlalchemy import (
    JSON,
    Boolean,
    Date,
    DateTime,
    ForeignKeyConstraint,
    Index,
    String,
    UniqueConstraint,
    Uuid,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base, TenantScopedMixin

JSON_TYPE = JSONB().with_variant(JSON(), "sqlite")


def _utcnow() -> datetime:
    return datetime.now(UTC)


class WikiNote(TenantScopedMixin, Base):
    """Metadata index for a Markdown note stored in local or GCS wiki storage."""

    __tablename__ = "wiki_notes"
    __table_args__ = (
        UniqueConstraint("user_id", "path", name="uq_wiki_notes_user_path"),
        UniqueConstraint("user_id", "daily_date", name="uq_wiki_notes_user_daily_date"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    path: Mapped[str] = mapped_column(String(500), nullable=False, index=True)
    title: Mapped[str] = mapped_column(String(300), nullable=False)
    etag: Mapped[str] = mapped_column(String(128), nullable=False, default="")
    wikilinks: Mapped[list[str]] = mapped_column(JSON_TYPE, nullable=False, default=list)
    tags: Mapped[list[str]] = mapped_column(JSON_TYPE, nullable=False, default=list)
    is_daily: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    daily_date: Mapped[date | None] = mapped_column(Date, nullable=True, index=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utcnow
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utcnow, onupdate=_utcnow
    )


class WikiEntityLink(TenantScopedMixin, Base):
    """Explicit link between a wiki note and a GTD entity (project, goal, or task)."""

    __tablename__ = "wiki_entity_links"
    __table_args__ = (
        ForeignKeyConstraint(
            ["user_id", "note_path"],
            ["wiki_notes.user_id", "wiki_notes.path"],
            ondelete="CASCADE",
            onupdate="CASCADE",
            name="fk_wiki_entity_links_user_note_path",
        ),
        UniqueConstraint(
            "user_id",
            "note_path",
            "entity_type",
            "entity_id",
            name="uq_wiki_entity_links_note_entity",
        ),
        Index("ix_wiki_entity_links_entity", "entity_type", "entity_id"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    note_path: Mapped[str] = mapped_column(
        String(500),
        nullable=False,
        index=True,
    )
    entity_type: Mapped[str] = mapped_column(String(20), nullable=False)
    entity_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), nullable=False, index=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utcnow
    )


class ActivityLog(TenantScopedMixin, Base):
    """Chronological activity log entry used to populate Daily Notes."""

    __tablename__ = "activity_logs"

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    event_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    occurred_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, index=True, default=_utcnow
    )
    event_type: Mapped[str] = mapped_column(String(50), nullable=False)
    entity_type: Mapped[str] = mapped_column(String(20), nullable=False)
    entity_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), nullable=True, index=True
    )
    source: Mapped[str] = mapped_column(String(20), nullable=False, default="web")
    summary: Mapped[str] = mapped_column(String(500), nullable=False)
    details: Mapped[dict[str, Any] | None] = mapped_column(JSON_TYPE, nullable=True)
