from __future__ import annotations

import uuid
from datetime import UTC, date, datetime
from typing import Any

from sqlalchemy import JSON, Date, DateTime, String, Text, UniqueConstraint, Uuid
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base, TenantScopedMixin

JSON_TYPE = JSONB().with_variant(JSON(), "sqlite")

WEEKLY_REVIEW_CHECKLIST_KEYS: tuple[str, ...] = (
    "email_reviewed",
    "brain_dump_done",
    "overdue_reviewed",
    "inbox_planned",
    "today_reviewed",
    "week_reviewed",
    "unscheduled_home_reviewed",
    "unscheduled_projects_reviewed",
    "waiting_for_reviewed",
    "someday_maybe_reviewed",
    "annual_goals_reviewed",
)


def default_checklist_state() -> dict[str, bool]:
    return {key: False for key in WEEKLY_REVIEW_CHECKLIST_KEYS}


def _utcnow() -> datetime:
    return datetime.now(UTC)


class WeeklyReview(TenantScopedMixin, Base):
    """Weekly GTD review session."""

    __tablename__ = "weekly_reviews"
    __table_args__ = (
        UniqueConstraint("user_id", "week_start_date", name="uq_weekly_reviews_user_week_start"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    week_start_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="in_progress")
    checklist_state: Mapped[dict[str, bool]] = mapped_column(
        JSON_TYPE, nullable=False, default=default_checklist_state
    )
    went_well: Mapped[str | None] = mapped_column(Text, nullable=True)
    stop_doing: Mapped[str | None] = mapped_column(Text, nullable=True)
    start_doing: Mapped[str | None] = mapped_column(Text, nullable=True)
    weekly_goals: Mapped[list[dict[str, Any]]] = mapped_column(
        JSON_TYPE, nullable=False, default=list
    )
    ai_summary: Mapped[str | None] = mapped_column(Text, nullable=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utcnow
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utcnow, onupdate=_utcnow
    )
