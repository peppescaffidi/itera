from __future__ import annotations

import uuid
from datetime import UTC, date, datetime
from enum import StrEnum
from typing import TYPE_CHECKING, Any

from sqlalchemy import (
    JSON,
    Date,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    Uuid,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base, TenantScopedMixin

if TYPE_CHECKING:
    from app.models.area import Area
    from app.models.goal import Goal
    from app.models.project import Project
    from app.models.task import Task

JSON_TYPE = JSONB().with_variant(JSON(), "sqlite")


def _utcnow() -> datetime:
    return datetime.now(UTC)


class HabitCadence(StrEnum):
    DAILY = "daily"
    WEEKDAYS = "weekdays"
    WEEKLY = "weekly"


class HabitMetricType(StrEnum):
    BOOLEAN = "boolean"
    COUNT = "count"
    QUANTITY = "quantity"


class HabitDirection(StrEnum):
    AT_LEAST = "at_least"
    AT_MOST = "at_most"


class HabitStatus(StrEnum):
    ACTIVE = "active"
    PAUSED = "paused"
    ARCHIVED = "archived"


class HabitLogType(StrEnum):
    ENTRY = "entry"
    FREEZE = "freeze"


class HabitLogSource(StrEnum):
    MANUAL = "manual"
    TASK = "task"
    APPLE_HEALTH = "apple_health"
    API = "api"
    MCP = "mcp"


class Habit(TenantScopedMixin, Base):
    """Tracked habit with cadence, target metric, streak freeze, and GTD links."""

    __tablename__ = "habits"

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    icon: Mapped[str] = mapped_column(String(64), nullable=False, default="flame")
    color: Mapped[str] = mapped_column(String(32), nullable=False, default="#10b981")
    cadence_type: Mapped[str] = mapped_column(
        String(20), nullable=False, default=HabitCadence.DAILY.value
    )
    target_weekdays: Mapped[list[int] | None] = mapped_column(JSON_TYPE, nullable=True)
    metric_type: Mapped[str] = mapped_column(
        String(20), nullable=False, default=HabitMetricType.BOOLEAN.value
    )
    direction: Mapped[str] = mapped_column(
        String(16), nullable=False, default=HabitDirection.AT_LEAST.value
    )
    target_value: Mapped[float] = mapped_column(Float, nullable=False, default=1.0)
    unit: Mapped[str | None] = mapped_column(String(64), nullable=True)
    status: Mapped[str] = mapped_column(
        String(20), nullable=False, default=HabitStatus.ACTIVE.value, index=True
    )
    paused_intervals: Mapped[list[dict[str, Any]]] = mapped_column(
        JSON_TYPE, nullable=False, default=list
    )
    freeze_allowance_per_month: Mapped[int] = mapped_column(Integer, nullable=False, default=2)
    start_date: Mapped[date] = mapped_column(Date, nullable=False)
    area_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("areas.id", ondelete="SET NULL"), nullable=True, index=True
    )
    goal_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("goals.id", ondelete="SET NULL"), nullable=True, index=True
    )
    linked_project_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("projects.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    health_metric_key: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)
    sort_order: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utcnow
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utcnow, onupdate=_utcnow
    )

    area: Mapped[Area | None] = relationship("Area")
    goal: Mapped[Goal | None] = relationship("Goal")
    linked_project: Mapped[Project | None] = relationship("Project")
    logs: Mapped[list[HabitLog]] = relationship(
        "HabitLog", back_populates="habit", cascade="all, delete-orphan"
    )
    tasks: Mapped[list[Task]] = relationship("Task", back_populates="habit")


class HabitLog(TenantScopedMixin, Base):
    """Daily entry or streak freeze log for a habit."""

    __tablename__ = "habit_logs"

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    habit_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("habits.id", ondelete="CASCADE"), nullable=False, index=True
    )
    log_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    log_type: Mapped[str] = mapped_column(
        String(16), nullable=False, default=HabitLogType.ENTRY.value
    )
    value: Mapped[float] = mapped_column(Float, nullable=False, default=1.0)
    source: Mapped[str] = mapped_column(
        String(24), nullable=False, default=HabitLogSource.MANUAL.value
    )
    task_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("tasks.id", ondelete="SET NULL"), nullable=True, index=True
    )
    external_id: Mapped[str | None] = mapped_column(String(255), nullable=True, index=True)
    note: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utcnow
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utcnow, onupdate=_utcnow
    )

    __table_args__ = (
        Index("ix_habit_logs_habit_date", "habit_id", "log_date"),
        UniqueConstraint("habit_id", "task_id", name="uq_habit_logs_habit_task"),
        UniqueConstraint(
            "habit_id", "source", "external_id", name="uq_habit_logs_habit_source_external_id"
        ),
    )

    habit: Mapped[Habit] = relationship("Habit", back_populates="logs")
    task: Mapped[Task | None] = relationship("Task")
