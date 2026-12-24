from __future__ import annotations

import uuid
from datetime import UTC, datetime
from typing import TYPE_CHECKING

from sqlalchemy import DateTime, Integer, String, UniqueConstraint, Uuid
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base, TenantScopedMixin

if TYPE_CHECKING:
    from app.models.project import Project
    from app.models.task import Task


def _utcnow() -> datetime:
    return datetime.now(UTC)


class Area(TenantScopedMixin, Base):
    """Macro-area of life/work (e.g. Home, Lavoro, Studio)."""

    __tablename__ = "areas"
    __table_args__ = (
        UniqueConstraint("user_id", "name", name="uq_areas_user_name"),
        UniqueConstraint("user_id", "slug", name="uq_areas_user_slug"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    slug: Mapped[str] = mapped_column(String(100), nullable=False)
    icon: Mapped[str] = mapped_column(String(50), nullable=False, default="folder")
    color: Mapped[str] = mapped_column(String(20), nullable=False, default="#64748b")
    sort_order: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utcnow
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utcnow, onupdate=_utcnow
    )

    projects: Mapped[list[Project]] = relationship(
        "Project", back_populates="area", cascade="all, delete-orphan"
    )
    tasks: Mapped[list[Task]] = relationship("Task", back_populates="area")
