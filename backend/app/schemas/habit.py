from __future__ import annotations

import uuid
from datetime import date, datetime, time
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.models.habit import (
    HabitCadence,
    HabitDirection,
    HabitLogSource,
    HabitLogType,
    HabitMetricType,
    HabitStatus,
)
from app.schemas.task import TaskOut

HabitPeriodStatus = Literal[
    "completed",
    "partial",
    "pending",
    "missed",
    "exceeded",
    "frozen",
    "paused",
    "rest",
    "in_progress",
    "on_track",
    "future",
]


class PausedInterval(BaseModel):
    start: date
    end: date | None = None


class HabitDayCellOut(BaseModel):
    date: date
    status: HabitPeriodStatus
    value: float
    target: float
    has_task_log: bool = False
    has_freeze: bool = False


class HabitLogOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    habit_id: uuid.UUID
    log_date: date
    log_type: HabitLogType
    value: float
    source: HabitLogSource
    task_id: uuid.UUID | None = None
    task_title: str | None = None
    external_id: str | None = None
    note: str | None = None
    created_at: datetime
    updated_at: datetime


def _validate_weekdays_list(v: list[int] | None) -> list[int] | None:
    if v is None:
        return None
    for d in v:
        if d < 0 or d > 6:
            raise ValueError("Weekday must be between 0 (Monday) and 6 (Sunday)")
    return sorted(set(v))


class HabitCreate(BaseModel):
    title: str = Field(..., min_length=1, max_length=255)
    description: str | None = None
    icon: str = Field(default="flame", min_length=1, max_length=64)
    color: str = Field(default="#10b981", min_length=1, max_length=32)
    cadence_type: HabitCadence = HabitCadence.DAILY
    target_weekdays: list[int] | None = None
    metric_type: HabitMetricType = HabitMetricType.BOOLEAN
    direction: HabitDirection = HabitDirection.AT_LEAST
    target_value: float = 1.0
    unit: str | None = Field(default=None, max_length=64)
    freeze_allowance_per_month: int = Field(default=2, ge=0)
    start_date: date | None = None
    area_id: uuid.UUID | None = None
    goal_id: uuid.UUID | None = None
    linked_project_id: uuid.UUID | None = None
    health_metric_key: str | None = Field(default=None, max_length=64)
    sort_order: int = 0

    @field_validator("title")
    @classmethod
    def title_must_not_be_blank(cls, v: str) -> str:
        stripped = v.strip()
        if not stripped:
            raise ValueError("Title cannot be empty")
        return stripped

    @field_validator("unit", "health_metric_key", mode="before")
    @classmethod
    def strip_optional_text(cls, v: str | None) -> str | None:
        if isinstance(v, str):
            stripped = v.strip()
            return stripped or None
        return v

    @field_validator("target_weekdays")
    @classmethod
    def validate_target_weekdays(cls, v: list[int] | None) -> list[int] | None:
        return _validate_weekdays_list(v)

    @model_validator(mode="after")
    def validate_cross_fields(self) -> HabitCreate:
        if self.cadence_type == HabitCadence.WEEKDAYS:
            if not self.target_weekdays:
                raise ValueError(
                    "target_weekdays must be a non-empty list when cadence_type is 'weekdays'"
                )
        else:
            self.target_weekdays = None

        if self.direction == HabitDirection.AT_LEAST and self.target_value <= 0:
            raise ValueError("target_value must be > 0 when direction is 'at_least'")
        if self.direction == HabitDirection.AT_MOST and self.target_value < 0:
            raise ValueError("target_value must be >= 0 when direction is 'at_most'")
        return self


class HabitUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=255)
    description: str | None = None
    icon: str | None = Field(default=None, min_length=1, max_length=64)
    color: str | None = Field(default=None, min_length=1, max_length=32)
    cadence_type: HabitCadence | None = None
    target_weekdays: list[int] | None = None
    metric_type: HabitMetricType | None = None
    direction: HabitDirection | None = None
    target_value: float | None = None
    unit: str | None = Field(default=None, max_length=64)
    status: HabitStatus | None = None
    freeze_allowance_per_month: int | None = Field(default=None, ge=0)
    start_date: date | None = None
    area_id: uuid.UUID | None = None
    goal_id: uuid.UUID | None = None
    linked_project_id: uuid.UUID | None = None
    health_metric_key: str | None = Field(default=None, max_length=64)
    sort_order: int | None = None

    @field_validator("title")
    @classmethod
    def title_must_not_be_blank(cls, v: str | None) -> str | None:
        if v is None:
            return None
        stripped = v.strip()
        if not stripped:
            raise ValueError("Title cannot be empty")
        return stripped

    @field_validator("unit", "health_metric_key", mode="before")
    @classmethod
    def strip_optional_text(cls, v: str | None) -> str | None:
        if isinstance(v, str):
            stripped = v.strip()
            return stripped or None
        return v

    @field_validator("target_weekdays")
    @classmethod
    def validate_target_weekdays(cls, v: list[int] | None) -> list[int] | None:
        return _validate_weekdays_list(v)

    @model_validator(mode="after")
    def validate_partial_cross_fields(self) -> HabitUpdate:
        if self.cadence_type == HabitCadence.WEEKDAYS and (
            "target_weekdays" in self.model_fields_set and not self.target_weekdays
        ):
            raise ValueError(
                "target_weekdays must be a non-empty list when cadence_type is 'weekdays'"
            )
        if (
            self.direction is not None
            and self.target_value is not None
            and self.direction == HabitDirection.AT_LEAST
            and self.target_value <= 0
        ):
            raise ValueError("target_value must be > 0 when direction is 'at_least'")
        if self.target_value is not None and self.target_value < 0:
            raise ValueError("target_value must be >= 0")
        return self


class HabitLogCreate(BaseModel):
    log_date: date | None = None
    value: float = Field(default=1.0, ge=0)
    mode: Literal["set", "increment"] = "increment"
    source: HabitLogSource = HabitLogSource.MANUAL
    external_id: str | None = Field(default=None, max_length=255)
    note: str | None = None


class HabitFreezeCreate(BaseModel):
    log_date: date | None = None
    note: str | None = None


class HabitCreateTaskRequest(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=500)
    due_date: date | None = None
    due_time: time | None = None
    priority: int = Field(default=3, ge=1, le=4)
    estimated_minutes: int | None = Field(default=None, ge=1)


class HabitOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    title: str
    description: str | None = None
    icon: str
    color: str
    cadence_type: HabitCadence
    target_weekdays: list[int] | None = None
    metric_type: HabitMetricType
    direction: HabitDirection
    target_value: float
    unit: str | None = None
    status: HabitStatus
    paused_intervals: list[PausedInterval] = Field(default_factory=list)
    freeze_allowance_per_month: int
    start_date: date
    area_id: uuid.UUID | None = None
    goal_id: uuid.UUID | None = None
    linked_project_id: uuid.UUID | None = None
    health_metric_key: str | None = None
    sort_order: int
    created_at: datetime
    updated_at: datetime

    area_name: str | None = None
    goal_title: str | None = None
    linked_project_name: str | None = None
    today_status: HabitPeriodStatus
    today_value: float
    current_period_status: HabitPeriodStatus
    current_period_value: float
    current_period_target: float
    current_period_progress: float
    current_streak: int
    best_streak: int
    streak_unit: Literal["days", "weeks"]
    adherence_30d: float
    freezes_used_this_month: int
    can_freeze_previous_period: bool
    previous_missed_date: date | None = None
    recent_history: list[HabitDayCellOut]
    linked_tasks_count: int
    today_has_task_log: bool


class HabitDetailOut(HabitOut):
    linked_tasks: list[TaskOut] = Field(default_factory=list)
    recent_logs: list[HabitLogOut] = Field(default_factory=list)


class HabitHistoryOut(BaseModel):
    habit_id: uuid.UUID
    start_date: date
    end_date: date
    cadence_type: HabitCadence
    direction: HabitDirection
    target_value: float
    unit: str | None = None
    cells: list[HabitDayCellOut]
    logs: list[HabitLogOut]


class HabitTodaySummaryOut(BaseModel):
    date: date
    due_today_count: int
    completed_today_count: int
    at_risk_streak_count: int
    habits: list[HabitOut]


class HabitLogMutationOut(BaseModel):
    habit: HabitOut
    log: HabitLogOut | None = None
