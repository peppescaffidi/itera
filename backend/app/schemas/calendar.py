import uuid
from datetime import date, datetime

from pydantic import BaseModel, ConfigDict, Field


class CalendarInfo(BaseModel):
    id: str
    summary: str
    primary: bool = False


class CalendarStatusOut(BaseModel):
    configured: bool
    connected: bool
    email: str | None = None
    selected_calendar_ids: list[str] = Field(default_factory=list)
    available_calendars: list[CalendarInfo] = Field(default_factory=list)
    last_synced_at: datetime | None = None


class OAuthStartOut(BaseModel):
    auth_url: str


class CalendarSelectRequest(BaseModel):
    selected_calendar_ids: list[str] = Field(..., min_length=1)


class CalendarSyncOut(BaseModel):
    synced_events: int
    last_synced_at: datetime


class CalendarEventOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    external_event_id: str
    calendar_id: str
    title: str
    start_at: datetime
    end_at: datetime
    is_all_day: bool
    location: str | None = None
    status: str


class FreeSlotOut(BaseModel):
    date: date
    start_at: datetime
    end_at: datetime
    duration_minutes: int


class CalendarEventsResponse(BaseModel):
    connected: bool
    last_synced_at: datetime | None = None
    events: list[CalendarEventOut] = Field(default_factory=list)
    free_slots: list[FreeSlotOut] = Field(default_factory=list)
