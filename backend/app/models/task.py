from __future__ import annotations

import uuid
from datetime import UTC, date, datetime, time
from enum import StrEnum
from typing import TYPE_CHECKING

from sqlalchemy import JSON, Date, DateTime, Float, ForeignKey, Integer, String, Text, Time, Uuid
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base, TenantScopedMixin

if TYPE_CHECKING:
    from app.models.area import Area
    from app.models.goal import Goal
    from app.models.habit import Habit
    from app.models.place import Place
    from app.models.project import Project


def _utcnow() -> datetime:
    return datetime.now(UTC)


class TaskStatus(StrEnum):
    INBOX = "inbox"
    ACTIVE = "active"
    WAITING_FOR = "waiting_for"
    SOMEDAY_MAYBE = "someday_maybe"
    DONE = "done"
    ARCHIVED = "archived"


class Task(TenantScopedMixin, Base):
    """Core GTD task item."""

    __tablename__ = "tasks"

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    title: Mapped[str] = mapped_column(String(500), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    status: Mapped[str] = mapped_column(
        String(30), nullable=False, default=TaskStatus.INBOX.value, index=True
    )
    priority: Mapped[int] = mapped_column(Integer, nullable=False, default=4, index=True)
    due_date: Mapped[date | None] = mapped_column(Date, nullable=True, index=True)
    due_time: Mapped[time | None] = mapped_column(Time, nullable=True)
    estimated_minutes: Mapped[int | None] = mapped_column(Integer, nullable=True)
    area_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("areas.id", ondelete="SET NULL"), nullable=True, index=True
    )
    project_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("projects.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    goal_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("goals.id", ondelete="SET NULL"), nullable=True, index=True
    )
    habit_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("habits.id", ondelete="SET NULL"), nullable=True, index=True
    )
    place_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("places.id", ondelete="SET NULL"), nullable=True, index=True
    )
    location_name: Mapped[str | None] = mapped_column(String(200), nullable=True)
    location_address: Mapped[str | None] = mapped_column(String(500), nullable=True)
    location_lat: Mapped[float | None] = mapped_column(Float, nullable=True)
    location_lng: Mapped[float | None] = mapped_column(Float, nullable=True)
    location_radius_meters: Mapped[int | None] = mapped_column(Integer, nullable=True)
    location_monogram: Mapped[str | None] = mapped_column(String(2), nullable=True)
    postpone_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    recurrence_rule: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    recurrence_parent_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("tasks.id", ondelete="SET NULL"), nullable=True, index=True
    )
    recurrence_occurrence_index: Mapped[int] = mapped_column(
        Integer, nullable=False, default=1, server_default="1"
    )
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utcnow
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utcnow, onupdate=_utcnow
    )

    area: Mapped[Area | None] = relationship("Area", back_populates="tasks")
    project: Mapped[Project | None] = relationship("Project", back_populates="tasks")
    goal: Mapped[Goal | None] = relationship("Goal")
    habit: Mapped[Habit | None] = relationship("Habit", back_populates="tasks")
    place: Mapped[Place | None] = relationship("Place", back_populates="tasks")
