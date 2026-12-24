from __future__ import annotations

import uuid
from datetime import date, datetime

from pydantic import BaseModel, Field


class HealthSleepNightIn(BaseModel):
    sleep_date: date
    total_sleep_minutes: float = Field(..., ge=0)
    in_bed_minutes: float | None = Field(default=None, ge=0)
    awake_minutes: float | None = Field(default=None, ge=0)
    rem_minutes: float | None = Field(default=None, ge=0)
    core_minutes: float | None = Field(default=None, ge=0)
    deep_minutes: float | None = Field(default=None, ge=0)
    bedtime_at: datetime | None = None
    wake_at: datetime | None = None
    source_name: str | None = Field(default=None, max_length=128)
    external_id: str | None = Field(default=None, max_length=255)


class HealthWorkoutIn(BaseModel):
    external_id: str = Field(..., min_length=1, max_length=255)
    workout_date: date
    activity_type: str = Field(..., min_length=1, max_length=64)
    activity_name: str = Field(..., min_length=1, max_length=128)
    started_at: datetime
    ended_at: datetime
    duration_minutes: float = Field(..., ge=0)
    active_energy_kcal: float | None = Field(default=None, ge=0)
    distance_meters: float | None = Field(default=None, ge=0)
    avg_heart_rate: float | None = Field(default=None, ge=0)
    is_indoor: bool | None = None
    source_name: str | None = Field(default=None, max_length=128)


class HealthSyncRequest(BaseModel):
    device_name: str | None = None
    timezone: str | None = None
    sleep_nights: list[HealthSleepNightIn] = Field(default_factory=list)
    workouts: list[HealthWorkoutIn] = Field(default_factory=list)


class HealthSyncResponse(BaseModel):
    sleep_upserted: int
    workouts_upserted: int
    workouts_counted: int
    workouts_excluded: int
    habit_logs_upserted: int
    tasks_completed: int
    completed_task_ids: list[uuid.UUID]
    completed_task_titles: list[str]
    synced_at: datetime


class HealthSleepNightOut(BaseModel):
    id: uuid.UUID
    sleep_date: date
    total_sleep_minutes: float
    total_sleep_hours: float
    in_bed_minutes: float | None
    awake_minutes: float | None
    rem_minutes: float | None
    core_minutes: float | None
    deep_minutes: float | None
    bedtime_at: datetime | None
    wake_at: datetime | None
    source_name: str | None
    external_id: str
    meets_target: bool | None
    synced_at: datetime


class HealthWorkoutOut(BaseModel):
    id: uuid.UUID
    external_id: str
    workout_date: date
    activity_type: str
    activity_name: str
    started_at: datetime
    ended_at: datetime
    duration_minutes: float
    active_energy_kcal: float | None
    distance_meters: float | None
    avg_heart_rate: float | None
    is_indoor: bool | None
    source_name: str | None
    counts_for_habits: bool
    matched_task_id: uuid.UUID | None
    matched_task_title: str | None
    synced_at: datetime


class HealthSummaryOut(BaseModel):
    enabled: bool
    last_synced_at: datetime | None
    last_device_name: str | None
    days: int
    sleep_target_hours: float | None
    sleep_habit_id: uuid.UUID | None
    sleep_avg_hours: float | None
    sleep_nights_passed: int
    sleep_nights_total: int
    latest_sleep: HealthSleepNightOut | None
    recent_sleep: list[HealthSleepNightOut]
    workouts_total_count: int
    workouts_counted_count: int
    workouts_total_minutes: float
    recent_workouts: list[HealthWorkoutOut]


class HealthSettingsOut(BaseModel):
    enabled: bool
    min_workout_minutes: int
    excluded_workout_types: list[str]
    auto_complete_linked_tasks: bool
    backfill_days: int
    last_synced_at: datetime | None
    last_device_name: str | None
    last_sleep_count: int
    last_workout_count: int


class HealthSettingsUpdate(BaseModel):
    enabled: bool | None = None
    min_workout_minutes: int | None = Field(default=None, ge=1, le=180)
    excluded_workout_types: list[str] | None = None
    auto_complete_linked_tasks: bool | None = None
    backfill_days: int | None = Field(default=None, ge=1, le=90)
