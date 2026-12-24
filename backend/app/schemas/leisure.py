import uuid
from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.models.leisure import LeisureCategory, LeisureStatus
from app.schemas.task import TaskOut

LeisureEnergyType = Literal["low", "medium", "high"]


def _strip_or_none(value: str | None) -> str | None:
    if value is None:
        return None
    stripped = value.strip()
    return stripped or None


_BLOCKED_URL_SCHEMES = ("javascript:", "data:", "vbscript:")


def _validate_safe_url(value: str | None) -> str | None:
    cleaned = _strip_or_none(value)
    if cleaned is None:
        return None
    if cleaned.lower().startswith(_BLOCKED_URL_SCHEMES):
        raise ValueError("URL scheme is not allowed")
    return cleaned


def normalize_tag(raw: str) -> str:
    """Normalize a single tag string: trim, strip leading #, collapse spaces, lowercase."""
    return " ".join(raw.strip().lstrip("#").strip().split()).lower()[:50]


def normalize_tags(tags: list[str] | None) -> list[str]:
    """Normalize, trim, filter non-empty, and deduplicate a list of tags preserving order."""
    if not tags:
        return []
    seen: set[str] = set()
    result: list[str] = []
    for raw in tags:
        if not isinstance(raw, str):
            continue
        cleaned = normalize_tag(raw)
        if cleaned and cleaned not in seen:
            seen.add(cleaned)
            result.append(cleaned)
    return result


class LeisureItemCreate(BaseModel):
    title: str = Field(..., min_length=1, max_length=500)
    category: LeisureCategory
    status: LeisureStatus = LeisureStatus.TO_CONSUME
    creator: str | None = Field(default=None, max_length=250)
    show_title: str | None = Field(default=None, max_length=300)
    url: str | None = Field(default=None, max_length=1000)
    energy_level: LeisureEnergyType | None = None
    estimated_minutes: int | None = Field(default=None, ge=1, le=10000)
    progress_note: str | None = Field(default=None, max_length=250)
    rating: int | None = Field(default=None, ge=1, le=5)
    notes: str | None = Field(default=None, max_length=4000)
    tags: list[str] = Field(default_factory=list)
    area_id: uuid.UUID | None = None
    goal_id: uuid.UUID | None = None

    @field_validator("title")
    @classmethod
    def title_must_not_be_blank(cls, v: str) -> str:
        stripped = v.strip()
        if not stripped:
            raise ValueError("Title cannot be empty")
        return stripped

    @field_validator("creator", "show_title", "progress_note", "notes", mode="before")
    @classmethod
    def blank_strings_to_none(cls, v: str | None) -> str | None:
        if isinstance(v, str):
            return _strip_or_none(v)
        return v

    @field_validator("url", mode="before")
    @classmethod
    def validate_url(cls, v: str | None) -> str | None:
        if isinstance(v, str):
            return _validate_safe_url(v)
        return v

    @field_validator("tags", mode="before")
    @classmethod
    def clean_tags(cls, v: list[str] | None) -> list[str]:
        if v is None:
            return []
        if not isinstance(v, list):
            raise ValueError("tags must be a list of strings")
        return normalize_tags(v)


class LeisureItemUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=500)
    category: LeisureCategory | None = None
    status: LeisureStatus | None = None
    creator: str | None = Field(default=None, max_length=250)
    show_title: str | None = Field(default=None, max_length=300)
    url: str | None = Field(default=None, max_length=1000)
    energy_level: LeisureEnergyType | None = None
    estimated_minutes: int | None = Field(default=None, ge=1, le=10000)
    progress_note: str | None = Field(default=None, max_length=250)
    rating: int | None = Field(default=None, ge=1, le=5)
    notes: str | None = Field(default=None, max_length=4000)
    tags: list[str] | None = None
    area_id: uuid.UUID | None = None
    goal_id: uuid.UUID | None = None

    @field_validator("title")
    @classmethod
    def title_must_not_be_blank(cls, v: str | None) -> str | None:
        if v is None:
            return None
        stripped = v.strip()
        if not stripped:
            raise ValueError("Title cannot be empty")
        return stripped

    @field_validator("creator", "show_title", "progress_note", "notes", mode="before")
    @classmethod
    def blank_strings_to_none(cls, v: str | None) -> str | None:
        if isinstance(v, str):
            return _strip_or_none(v)
        return v

    @field_validator("url", mode="before")
    @classmethod
    def validate_url(cls, v: str | None) -> str | None:
        if isinstance(v, str):
            return _validate_safe_url(v)
        return v

    @field_validator("tags", mode="before")
    @classmethod
    def clean_tags(cls, v: list[str] | None) -> list[str] | None:
        if v is None:
            return None
        if not isinstance(v, list):
            raise ValueError("tags must be a list of strings")
        return normalize_tags(v)


class LeisureItemOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    title: str
    category: str
    status: str
    creator: str | None = None
    show_title: str | None = None
    source: str = "manual"
    external_id: str | None = None
    external_metadata: dict[str, Any] | None = None
    url: str | None = None
    energy_level: str | None = None
    estimated_minutes: int | None = None
    progress_note: str | None = None
    rating: int | None = None
    notes: str | None = None
    tags: list[str] = Field(default_factory=list)
    area_id: uuid.UUID | None = None
    area_name: str | None = None
    goal_id: uuid.UUID | None = None
    goal_title: str | None = None
    linked_task_id: uuid.UUID | None = None
    linked_task_title: str | None = None
    started_at: datetime | None = None
    completed_at: datetime | None = None
    created_at: datetime
    updated_at: datetime


class PodcastShowSummaryOut(BaseModel):
    show_title: str
    creator: str | None = None
    in_progress_count: int = 0
    completed_count: int = 0
    to_consume_count: int = 0
    total_count: int = 0
    last_activity_at: datetime | None = None
    sources: list[str] = Field(default_factory=list)


class LeisureCountsOut(BaseModel):
    suggested: int = 0
    to_consume: int
    in_progress: int
    paused: int
    completed: int
    dropped: int
    active_total: int
    history_total: int
    by_category: dict[str, int]
    completed_by_category: dict[str, int]


class LeisurePromoteTaskRequest(BaseModel):
    status: Literal["inbox", "active"] = "inbox"
    title: str | None = Field(default=None, max_length=500)

    @field_validator("title", mode="before")
    @classmethod
    def blank_title_to_none(cls, v: str | None) -> str | None:
        if isinstance(v, str):
            return _strip_or_none(v)
        return v


class LeisurePromoteTaskOut(BaseModel):
    item: LeisureItemOut
    task: TaskOut


class LeisureProfileOut(BaseModel):
    bio_preferences: str = ""
    favorite_tags: list[str] = Field(default_factory=list)
    avoid_tags: list[str] = Field(default_factory=list)


class LeisureProfileUpdate(BaseModel):
    bio_preferences: str = Field(default="", max_length=2000)
    favorite_tags: list[str] = Field(default_factory=list)
    avoid_tags: list[str] = Field(default_factory=list)

    @field_validator("bio_preferences", mode="before")
    @classmethod
    def clean_bio(cls, v: str | None) -> str:
        if v is None:
            return ""
        return v.strip()

    @field_validator("favorite_tags", "avoid_tags", mode="before")
    @classmethod
    def clean_profile_tags(cls, v: list[str] | None) -> list[str]:
        if v is None:
            return []
        if not isinstance(v, list):
            raise ValueError("tags must be a list of strings")
        return normalize_tags(v)
