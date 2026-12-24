from __future__ import annotations

import uuid
from datetime import UTC, date, datetime
from typing import TYPE_CHECKING

from sqlalchemy import Boolean, Date, DateTime, Float, ForeignKey, String, UniqueConstraint, Uuid
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base, TenantScopedMixin

if TYPE_CHECKING:
    from app.models.task import Task


def _utcnow() -> datetime:
    return datetime.now(UTC)


class HealthSleepNight(TenantScopedMixin, Base):
    """Aggregated nightly sleep record synced from Apple Health."""

    __tablename__ = "health_sleep_nights"
    __table_args__ = (
        UniqueConstraint("user_id", "sleep_date", name="uq_health_sleep_nights_user_date"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    sleep_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    total_sleep_minutes: Mapped[float] = mapped_column(Float, nullable=False)
    in_bed_minutes: Mapped[float | None] = mapped_column(Float, nullable=True)
    awake_minutes: Mapped[float | None] = mapped_column(Float, nullable=True)
    rem_minutes: Mapped[float | None] = mapped_column(Float, nullable=True)
    core_minutes: Mapped[float | None] = mapped_column(Float, nullable=True)
    deep_minutes: Mapped[float | None] = mapped_column(Float, nullable=True)
    bedtime_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    wake_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    source_name: Mapped[str | None] = mapped_column(String(128), nullable=True)
    external_id: Mapped[str] = mapped_column(String(255), nullable=False)
    synced_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utcnow
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utcnow
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utcnow, onupdate=_utcnow
    )


class HealthWorkout(TenantScopedMixin, Base):
    """Workout session synced from Apple Health with optional linked task match."""

    __tablename__ = "health_workouts"
    __table_args__ = (
        UniqueConstraint("user_id", "external_id", name="uq_health_workouts_user_ext_id"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    external_id: Mapped[str] = mapped_column(String(255), nullable=False, index=True)
    workout_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    activity_type: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    activity_name: Mapped[str] = mapped_column(String(128), nullable=False)
    started_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, index=True
    )
    ended_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    duration_minutes: Mapped[float] = mapped_column(Float, nullable=False)
    active_energy_kcal: Mapped[float | None] = mapped_column(Float, nullable=True)
    distance_meters: Mapped[float | None] = mapped_column(Float, nullable=True)
    avg_heart_rate: Mapped[float | None] = mapped_column(Float, nullable=True)
    is_indoor: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    source_name: Mapped[str | None] = mapped_column(String(128), nullable=True)
    counts_for_habits: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    matched_task_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("tasks.id", ondelete="SET NULL"), nullable=True, index=True
    )
    synced_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utcnow
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utcnow
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utcnow, onupdate=_utcnow
    )

    matched_task: Mapped[Task | None] = relationship("Task")
