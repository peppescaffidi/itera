import uuid
from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.models.leisure import LeisureCategory
from app.services.goal_coach_prompts import CoachingMode


class AISettingsOut(BaseModel):
    provider: str
    model: str
    base_url: str
    has_api_key: bool
    api_key_masked: str
    temperature: float
    timezone: str
    work_start_hour: int
    work_end_hour: int


class AISettingsUpdate(BaseModel):
    provider: str = Field(..., min_length=1, max_length=50)
    model: str = Field(..., min_length=1, max_length=150)
    base_url: str | None = Field(default=None, max_length=500)
    api_key: str | None = None
    clear_api_key: bool = False
    temperature: float = Field(default=0.3, ge=0.0, le=2.0)
    timezone: str = Field(default="Europe/Rome", min_length=1, max_length=64)
    work_start_hour: int = Field(default=8, ge=0, le=23)
    work_end_hour: int = Field(default=20, ge=1, le=24)


class AITestRequest(BaseModel):
    provider: str | None = None
    model: str | None = None
    base_url: str | None = None
    api_key: str | None = None


class AITestOut(BaseModel):
    ok: bool
    provider: str
    model: str
    message: str
    latency_ms: int


class FocusAdvisorRequest(BaseModel):
    available_minutes: int | None = Field(default=None, ge=5, le=480)
    energy_level: Literal["low", "medium", "high"] | None = None
    focus_note: str | None = Field(default=None, max_length=500)


class FocusRecommendationOut(BaseModel):
    task_id: str | None = None
    title: str
    reason: str
    suggested_minutes: int | None = None


class FocusAdvisorOut(BaseModel):
    summary: str
    recommendations: list[FocusRecommendationOut] = Field(default_factory=list)
    provider: str
    model: str
    generated_at: datetime


class WeeklyReviewCopilotRequest(BaseModel):
    review_id: uuid.UUID


class ChronicPostponedTaskOut(BaseModel):
    id: uuid.UUID
    title: str
    postpone_count: int


class WeeklyReviewCopilotOut(BaseModel):
    review_id: uuid.UUID
    summary: str
    went_well_draft: str
    stop_doing_draft: str
    start_doing_draft: str
    suggested_weekly_goals: list[str] = Field(default_factory=list)
    chronic_postponed_tasks: list[ChronicPostponedTaskOut] = Field(default_factory=list)
    provider: str
    model: str


class AIChatRequest(BaseModel):
    message: str = Field(..., min_length=1, max_length=4000)
    session_id: str = Field(default="default", min_length=1, max_length=64)
    coaching_mode: CoachingMode | None = None
    year: int | None = Field(default=None, ge=2000, le=2100)
    quarter_number: int | None = Field(default=None, ge=1, le=4)


class GoalCoachDraftRequest(BaseModel):
    coaching_mode: CoachingMode
    session_id: str = Field(default="default", min_length=1, max_length=64)
    year: int | None = Field(default=None, ge=2000, le=2100)
    quarter_number: int | None = Field(default=None, ge=1, le=4)


class GoalCoachDraftResponse(BaseModel):
    coaching_mode: CoachingMode
    summary: str
    annual_plan_patch: dict[str, Any] | None = None
    quarter_patch: dict[str, Any] | None = None
    suggested_goals: list[dict[str, Any]] = Field(default_factory=list)
    suggested_smart_actions: list[dict[str, Any]] = Field(default_factory=list)


class AIMessageOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    session_id: str
    context_type: str
    role: str
    content: str
    metadata_json: dict[str, Any] = Field(default_factory=dict)
    created_at: datetime


class AIChatResponse(BaseModel):
    user_message: AIMessageOut
    assistant_message: AIMessageOut
    provider: str
    model: str


class LeisureAdvisorRequest(BaseModel):
    available_minutes: int | None = Field(default=None, ge=5, le=480)
    energy_level: Literal["low", "medium", "high"] | None = None
    mode: Literal["mix", "backlog_only", "discover_only"] = "mix"
    categories: list[LeisureCategory] | None = None
    mood_note: str | None = Field(default=None, max_length=500)

    @field_validator("mood_note", mode="before")
    @classmethod
    def clean_mood_note(cls, v: str | None) -> str | None:
        if isinstance(v, str):
            stripped = v.strip()
            return stripped or None
        return v


class LeisureRecommendationOut(BaseModel):
    source: Literal["in_progress", "paused", "backlog", "discovery"]
    leisure_item_id: str | None = None
    title: str
    category: LeisureCategory
    creator: str | None = None
    reason: str
    suggested_minutes: int | None = None
    energy_level: Literal["low", "medium", "high"] | None = None
    tags: list[str] = Field(default_factory=list)


class LeisureAdvisorOut(BaseModel):
    summary: str
    recommendations: list[LeisureRecommendationOut] = Field(default_factory=list)
    provider: str
    model: str
    generated_at: datetime
