import math
import uuid
from datetime import date, datetime, time
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.schemas.location_base import ResolvedLocationOut
from app.schemas.place import PlaceSummaryOut

TaskStatusType = Literal["inbox", "active", "waiting_for", "someday_maybe", "done", "archived"]
RecurrenceFrequency = Literal["daily", "weekdays", "weekends", "weekly", "monthly", "yearly"]


class RecurrenceRule(BaseModel):
    frequency: RecurrenceFrequency
    interval: int = Field(default=1, ge=1, le=365)
    weekdays: list[int] | None = None
    day_of_month: int | None = Field(default=None, ge=1, le=31)
    month_of_year: int | None = Field(default=None, ge=1, le=12)
    ordinal: int | None = None
    ordinal_weekday: int | None = Field(default=None, ge=0, le=6)
    end_date: date | None = None
    max_occurrences: int | None = Field(default=None, ge=1)
    label: str | None = None

    @field_validator("weekdays")
    @classmethod
    def validate_weekdays(cls, v: list[int] | None) -> list[int] | None:
        if v is None:
            return None
        for d in v:
            if d < 0 or d > 6:
                raise ValueError("Weekday must be between 0 (Monday) and 6 (Sunday)")
        deduped = sorted(set(v))
        return deduped or None

    @field_validator("ordinal")
    @classmethod
    def validate_ordinal(cls, v: int | None) -> int | None:
        if v is not None and v not in {1, 2, 3, 4, -1}:
            raise ValueError("Ordinal must be one of 1, 2, 3, 4, or -1")
        return v


class TaskCreate(BaseModel):
    title: str = Field(..., min_length=1, max_length=500)
    description: str | None = None
    status: TaskStatusType | None = None
    priority: int = Field(default=4, ge=1, le=4)
    due_date: date | None = None
    due_time: time | None = None
    estimated_minutes: int | None = Field(default=None, ge=1)
    area_id: uuid.UUID | None = None
    project_id: uuid.UUID | None = None
    goal_id: uuid.UUID | None = None
    habit_id: uuid.UUID | None = None
    recurrence_rule: RecurrenceRule | None = None
    place_id: uuid.UUID | None = None
    location_name: str | None = Field(default=None, max_length=200)
    location_address: str | None = Field(default=None, max_length=500)
    location_lat: float | None = Field(default=None, ge=-90, le=90)
    location_lng: float | None = Field(default=None, ge=-180, le=180)
    location_radius_meters: int | None = Field(default=None, ge=30, le=2000)
    location_monogram: str | None = Field(default=None, max_length=2)

    @field_validator("title")
    @classmethod
    def title_must_not_be_blank(cls, v: str) -> str:
        stripped = v.strip()
        if not stripped:
            raise ValueError("Title cannot be empty")
        return stripped

    @field_validator("location_name", "location_address", "location_monogram", mode="before")
    @classmethod
    def blank_location_strings_to_none(cls, v: str | None) -> str | None:
        if isinstance(v, str):
            stripped = v.strip()
            return stripped or None
        return v

    @field_validator("location_lat", "location_lng")
    @classmethod
    def coords_must_be_finite(cls, v: float | None) -> float | None:
        if v is not None and not math.isfinite(v):
            raise ValueError("Coordinate must be a finite number")
        return v

    @model_validator(mode="after")
    def validate_lat_lng_pair(self) -> "TaskCreate":
        if (self.location_lat is None) != (self.location_lng is None):
            raise ValueError("location_lat and location_lng must be provided together")
        return self


class TaskUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=500)
    description: str | None = None
    status: TaskStatusType | None = None
    priority: int | None = Field(default=None, ge=1, le=4)
    due_date: date | None = None
    due_time: time | None = None
    estimated_minutes: int | None = Field(default=None, ge=1)
    area_id: uuid.UUID | None = None
    project_id: uuid.UUID | None = None
    goal_id: uuid.UUID | None = None
    habit_id: uuid.UUID | None = None
    recurrence_rule: RecurrenceRule | None = None
    place_id: uuid.UUID | None = None
    location_name: str | None = Field(default=None, max_length=200)
    location_address: str | None = Field(default=None, max_length=500)
    location_lat: float | None = Field(default=None, ge=-90, le=90)
    location_lng: float | None = Field(default=None, ge=-180, le=180)
    location_radius_meters: int | None = Field(default=None, ge=30, le=2000)
    location_monogram: str | None = Field(default=None, max_length=2)

    @field_validator("title")
    @classmethod
    def title_must_not_be_blank(cls, v: str | None) -> str | None:
        if v is None:
            return v
        stripped = v.strip()
        if not stripped:
            raise ValueError("Title cannot be empty")
        return stripped

    @field_validator("location_name", "location_address", "location_monogram", mode="before")
    @classmethod
    def blank_location_strings_to_none(cls, v: str | None) -> str | None:
        if isinstance(v, str):
            stripped = v.strip()
            return stripped or None
        return v

    @field_validator("location_lat", "location_lng")
    @classmethod
    def coords_must_be_finite(cls, v: float | None) -> float | None:
        if v is not None and not math.isfinite(v):
            raise ValueError("Coordinate must be a finite number")
        return v


class TaskOut(BaseModel):
    model_config = ConfigDict(from_attributes=True, extra="allow")

    id: uuid.UUID
    title: str
    description: str | None = None
    status: str
    priority: int
    due_date: date | None = None
    due_time: time | None = None
    estimated_minutes: int | None = None
    area_id: uuid.UUID | None = None
    area_name: str | None = None
    project_id: uuid.UUID | None = None
    project_name: str | None = None
    goal_id: uuid.UUID | None = None
    goal_title: str | None = None
    habit_id: uuid.UUID | None = None
    habit_title: str | None = None
    habit_color: str | None = None
    habit_icon: str | None = None
    place_id: uuid.UUID | None = None
    location_name: str | None = None
    location_address: str | None = None
    location_lat: float | None = None
    location_lng: float | None = None
    location_radius_meters: int | None = None
    location_monogram: str | None = None
    place: PlaceSummaryOut | None = None
    resolved_location: ResolvedLocationOut | None = None
    postpone_count: int
    recurrence_rule: RecurrenceRule | None = None
    recurrence_parent_id: uuid.UUID | None = None
    recurrence_occurrence_index: int = 1
    obsolete_next_task_id: uuid.UUID | None = None
    completed_at: datetime | None = None
    created_at: datetime
    updated_at: datetime


class TaskCountsOut(BaseModel):
    inbox: int
    today: int
    overdue: int
    upcoming: int
    waiting_for: int
    someday_maybe: int
    geolocated_open: int = 0
    pending_visits: int = 0


class QuickAddRequest(BaseModel):
    text: str = Field(..., min_length=1)
    reference_date: date | None = None
    default_area_id: uuid.UUID | None = None
    default_project_id: uuid.UUID | None = None
    default_status: TaskStatusType | None = None
    default_due_date: date | None = None


class ParsePreviewOut(BaseModel):
    title: str
    priority: int
    due_date: date | None = None
    due_time: time | None = None
    estimated_minutes: int | None = None
    status: str
    area_id: uuid.UUID | None = None
    area_name: str | None = None
    project_id: uuid.UUID | None = None
    project_name: str | None = None
    place_id: uuid.UUID | None = None
    place_name: str | None = None
    place_monogram: str | None = None
    recurrence_rule: RecurrenceRule | None = None
    warnings: list[str] = Field(default_factory=list)


class QuickAddResponse(BaseModel):
    task: TaskOut
    warnings: list[str] = Field(default_factory=list)
