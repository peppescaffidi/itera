from __future__ import annotations

import uuid
from datetime import UTC, datetime
from typing import TYPE_CHECKING, Any

from sqlalchemy import (
    JSON,
    DateTime,
    ForeignKey,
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
    from app.models.goal import Goal

JSON_TYPE = JSONB().with_variant(JSON(), "sqlite")

DEFAULT_RETROSPECTIVE: dict[str, str] = {
    "work": "",
    "relationships_personal": "",
    "health": "",
    "finances": "",
    "other": "",
}


def _utcnow() -> datetime:
    return datetime.now(UTC)


def default_retrospective() -> dict[str, str]:
    return dict(DEFAULT_RETROSPECTIVE)


class AnnualPlan(TenantScopedMixin, Base):
    """Annual life/work strategic plan (10-step framework)."""

    __tablename__ = "annual_plans"
    __table_args__ = (UniqueConstraint("user_id", "year", name="uq_annual_plans_user_year"),)

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    year: Mapped[int] = mapped_column(Integer, nullable=False, index=True)
    vision_3_5y: Mapped[str | None] = mapped_column(Text, nullable=True)
    retrospective: Mapped[dict[str, Any]] = mapped_column(
        JSON_TYPE, nullable=False, default=default_retrospective
    )
    money_no_object: Mapped[str | None] = mapped_column(Text, nullable=True)
    principles: Mapped[str | None] = mapped_column(Text, nullable=True)
    mission: Mapped[str | None] = mapped_column(Text, nullable=True)
    year_title: Mapped[str | None] = mapped_column(String(255), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utcnow
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utcnow, onupdate=_utcnow
    )

    quarters: Mapped[list[Quarter]] = relationship(
        "Quarter",
        back_populates="annual_plan",
        cascade="all, delete-orphan",
        order_by="Quarter.quarter_number",
    )
    goals: Mapped[list[Goal]] = relationship(
        "Goal",
        back_populates="annual_plan",
        cascade="all, delete-orphan",
    )


class Quarter(TenantScopedMixin, Base):
    """Quarterly theme and notes belonging to an AnnualPlan."""

    __tablename__ = "quarters"
    __table_args__ = (
        UniqueConstraint("annual_plan_id", "quarter_number", name="uq_quarters_plan_number"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    annual_plan_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("annual_plans.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    quarter_number: Mapped[int] = mapped_column(Integer, nullable=False)
    theme: Mapped[str | None] = mapped_column(String(255), nullable=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utcnow
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utcnow, onupdate=_utcnow
    )

    annual_plan: Mapped[AnnualPlan] = relationship("AnnualPlan", back_populates="quarters")
    goals: Mapped[list[Goal]] = relationship("Goal", back_populates="quarter")
