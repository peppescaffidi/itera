from __future__ import annotations

import uuid
from datetime import UTC, datetime
from enum import StrEnum
from typing import TYPE_CHECKING, Any

from sqlalchemy import JSON, DateTime, ForeignKey, Integer, String, Text, UniqueConstraint, Uuid
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base, TenantScopedMixin

if TYPE_CHECKING:
    from app.models.area import Area
    from app.models.goal import Goal
    from app.models.task import Task

JSON_TYPE = JSONB().with_variant(JSON(), "sqlite")


def _utcnow() -> datetime:
    return datetime.now(UTC)


class LeisureCategory(StrEnum):
    BOOK = "book"
    MOVIE = "movie"
    SERIES = "series"
    VIDEO = "video"
    COURSE = "course"
    PODCAST = "podcast"
    GAME = "game"


class LeisureStatus(StrEnum):
    SUGGESTED = "suggested"
    TO_CONSUME = "to_consume"
    IN_PROGRESS = "in_progress"
    PAUSED = "paused"
    COMPLETED = "completed"
    DROPPED = "dropped"
    REJECTED = "rejected"


class LeisureEnergy(StrEnum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"


class LeisureSource(StrEnum):
    MANUAL = "manual"
    MCP = "mcp"
    APPLE_PODCASTS = "apple_podcasts"
    SPOTIFY = "spotify"


class LeisureItem(TenantScopedMixin, Base):
    """Saved media/leisure backlog and consumption history item."""

    __tablename__ = "leisure_items"
    __table_args__ = (
        UniqueConstraint(
            "user_id", "source", "external_id", name="uq_leisure_items_user_source_external_id"
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    title: Mapped[str] = mapped_column(String(500), nullable=False)
    category: Mapped[str] = mapped_column(String(30), nullable=False, index=True)
    status: Mapped[str] = mapped_column(
        String(30), nullable=False, default=LeisureStatus.TO_CONSUME.value, index=True
    )
    creator: Mapped[str | None] = mapped_column(String(250), nullable=True)
    show_title: Mapped[str | None] = mapped_column(String(300), nullable=True, index=True)
    source: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        default=LeisureSource.MANUAL.value,
        server_default=LeisureSource.MANUAL.value,
        index=True,
    )
    external_id: Mapped[str | None] = mapped_column(String(255), nullable=True, index=True)
    external_metadata: Mapped[dict[str, Any] | None] = mapped_column(JSON_TYPE, nullable=True)
    url: Mapped[str | None] = mapped_column(String(1000), nullable=True)
    energy_level: Mapped[str | None] = mapped_column(String(20), nullable=True, index=True)
    estimated_minutes: Mapped[int | None] = mapped_column(Integer, nullable=True)
    progress_note: Mapped[str | None] = mapped_column(String(250), nullable=True)
    rating: Mapped[int | None] = mapped_column(Integer, nullable=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    tags: Mapped[list[str]] = mapped_column(JSON_TYPE, nullable=False, default=list)
    area_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("areas.id", ondelete="SET NULL"), nullable=True, index=True
    )
    goal_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("goals.id", ondelete="SET NULL"), nullable=True, index=True
    )
    linked_task_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("tasks.id", ondelete="SET NULL"), nullable=True, index=True
    )
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utcnow
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utcnow, onupdate=_utcnow
    )

    area: Mapped[Area | None] = relationship("Area")
    goal: Mapped[Goal | None] = relationship("Goal")
    linked_task: Mapped[Task | None] = relationship("Task", foreign_keys=[linked_task_id])
