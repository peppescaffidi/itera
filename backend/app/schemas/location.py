import math
import uuid
from datetime import date, datetime, time
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.schemas.location_base import ResolvedLocationOut
from app.schemas.task import TaskOut


class PlaceSearchResultOut(BaseModel):
    provider: str
    external_place_id: str | None = None
    name: str
    address: str | None = None
    latitude: float
    longitude: float


class LocationSearchResponse(BaseModel):
    provider: str
    results: list[PlaceSearchResultOut] = Field(default_factory=list)


class LastPositionOut(BaseModel):
    latitude: float
    longitude: float
    accuracy_meters: float | None = None
    recorded_at: datetime
    source: str


class LocationSettingsOut(BaseModel):
    enabled: bool
    webhook_configured: bool
    webhook_url: str
    webhook_token_masked: str = ""
    min_dwell_seconds: int
    default_radius_meters: int
    revisit_cooldown_minutes: int
    places_provider: str
    last_position: LastPositionOut | None = None


class LocationSettingsUpdate(BaseModel):
    enabled: bool | None = None
    min_dwell_seconds: int | None = None
    default_radius_meters: int | None = None
    revisit_cooldown_minutes: int | None = None


class WebhookTokenRotateOut(BaseModel):
    webhook_token: str
    webhook_url: str
    settings: LocationSettingsOut


class LocationVisitOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    task_id: uuid.UUID
    place_id: uuid.UUID | None = None
    location_label: str
    latitude: float
    longitude: float
    source: str
    arrived_at: datetime
    departed_at: datetime | None = None
    dwell_seconds: int
    min_distance_meters: float | None = None
    status: str
    resolved_at: datetime | None = None
    followup_task_id: uuid.UUID | None = None
    created_at: datetime
    updated_at: datetime


class PendingVisitItemOut(BaseModel):
    visit_id: uuid.UUID
    task_id: uuid.UUID
    task_title: str
    task_status: str
    task_priority: int
    task_due_date: date | None = None
    area_id: uuid.UUID | None = None
    area_name: str | None = None
    project_id: uuid.UUID | None = None
    project_name: str | None = None
    goal_id: uuid.UUID | None = None
    goal_title: str | None = None
    arrived_at: datetime
    departed_at: datetime | None = None
    dwell_seconds: int
    min_distance_meters: float | None = None
    source: str


class PendingVisitGroupOut(BaseModel):
    group_key: str
    place_id: uuid.UUID | None = None
    location_label: str
    monogram: str
    color: str | None = None
    latitude: float
    longitude: float
    source: str
    arrived_at: datetime
    departed_at: datetime | None = None
    dwell_seconds: int
    visits: list[PendingVisitItemOut] = Field(default_factory=list)


class PendingVisitsOut(BaseModel):
    groups: list[PendingVisitGroupOut] = Field(default_factory=list)
    total_pending_tasks: int = 0


class FollowUpTaskIn(BaseModel):
    title: str = Field(..., min_length=1, max_length=500)
    due_date: date | None = None
    due_time: time | None = None
    status: Literal["active", "waiting_for"] = "active"
    priority: int = Field(default=4, ge=1, le=4)
    keep_location: bool = False

    @field_validator("title")
    @classmethod
    def title_must_not_be_blank(cls, v: str) -> str:
        stripped = v.strip()
        if not stripped:
            raise ValueError("Follow-up title cannot be empty")
        return stripped


class VisitResolveIn(BaseModel):
    action: Literal["complete", "not_yet", "dismiss"]
    followup: FollowUpTaskIn | None = None


class VisitResolveOut(BaseModel):
    visit: LocationVisitOut
    completed_task: TaskOut | None = None
    followup_task: TaskOut | None = None


class TimelineImportOut(BaseModel):
    segments_scanned: int
    visits_matched: int
    pending_created: int


class CheckinIn(BaseModel):
    latitude: float = Field(..., ge=-90, le=90)
    longitude: float = Field(..., ge=-180, le=180)
    accuracy_meters: float | None = Field(default=None, ge=0)

    @field_validator("latitude", "longitude")
    @classmethod
    def coords_must_be_finite(cls, v: float) -> float:
        if not math.isfinite(v):
            raise ValueError("Coordinate must be a finite number")
        return v

    @field_validator("accuracy_meters")
    @classmethod
    def accuracy_must_be_finite(cls, v: float | None) -> float | None:
        if v is not None and not math.isfinite(v):
            raise ValueError("Accuracy must be a finite number")
        return v


class CheckinOut(BaseModel):
    last_position: LastPositionOut
    matched_count: int
    pending_visits: list[LocationVisitOut] = Field(default_factory=list)


__all__ = [
    "CheckinIn",
    "CheckinOut",
    "FollowUpTaskIn",
    "LastPositionOut",
    "LocationSearchResponse",
    "LocationSettingsOut",
    "LocationSettingsUpdate",
    "LocationVisitOut",
    "PendingVisitGroupOut",
    "PendingVisitItemOut",
    "PendingVisitsOut",
    "PlaceSearchResultOut",
    "ResolvedLocationOut",
    "TimelineImportOut",
    "VisitResolveIn",
    "VisitResolveOut",
    "WebhookTokenRotateOut",
]
