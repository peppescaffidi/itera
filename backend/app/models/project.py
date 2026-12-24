from __future__ import annotations

import uuid
from datetime import UTC, datetime
from typing import TYPE_CHECKING

from sqlalchemy import Boolean, DateTime, ForeignKey, Integer, String, Uuid
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base, TenantScopedMixin

if TYPE_CHECKING:
    from app.models.area import Area
    from app.models.goal import Goal
    from app.models.task import Task


def _utcnow() -> datetime:
    return datetime.now(UTC)


class Project(TenantScopedMixin, Base):
    """Project or subproject belonging to an Area (and optionally a Goal in M1.2)."""

    __tablename__ = "projects"

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    area_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("areas.id", ondelete="CASCADE"), nullable=False, index=True
    )
    parent_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("projects.id", ondelete="CASCADE"), nullable=True, index=True
    )
    goal_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("goals.id", ondelete="SET NULL"), nullable=True, index=True
    )
    name: Mapped[str] = mapped_column(String(150), nullable=False)
    color: Mapped[str | None] = mapped_column(String(20), nullable=True)
    is_archived: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    sort_order: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utcnow
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utcnow, onupdate=_utcnow
    )

    area: Mapped[Area] = relationship("Area", back_populates="projects")
    parent: Mapped[Project | None] = relationship(
        "Project", remote_side=[id], back_populates="subprojects"
    )
    subprojects: Mapped[list[Project]] = relationship(
        "Project", back_populates="parent", cascade="all, delete-orphan"
    )
    tasks: Mapped[list[Task]] = relationship("Task", back_populates="project")
    goal: Mapped[Goal | None] = relationship("Goal")
