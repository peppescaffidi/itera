import uuid
from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.schemas.annual_plan import AntiFailureRule, MicroGoalItem
from app.schemas.goal import GoalOut, SmartActionItem
from app.schemas.task import TaskOut


def _normalize_optional_notes(value: object) -> object:
    """Trim string notes and collapse empty/whitespace-only strings to None."""
    if isinstance(value, str):
        stripped = value.strip()
        return stripped or None
    return value


class WeeklyGoalItem(BaseModel):
    id: str = Field(..., min_length=1)
    text: str = Field(..., min_length=1)
    completed: bool = False
    notes: str | None = None

    @field_validator("notes", mode="before")
    @classmethod
    def _normalize_notes(cls, value: object) -> object:
        return _normalize_optional_notes(value)


class WeeklyGoalPatch(BaseModel):
    completed: bool | None = None
    notes: str | None = None

    @field_validator("notes", mode="before")
    @classmethod
    def _normalize_notes(cls, value: object) -> object:
        return _normalize_optional_notes(value)


class WeeklyReviewCurrentRequest(BaseModel):
    reference_date: date | None = None


class WeeklyReviewUpdate(BaseModel):
    checklist_state: dict[str, bool] | None = None
    went_well: str | None = None
    stop_doing: str | None = None
    start_doing: str | None = None
    weekly_goals: list[WeeklyGoalItem] | None = None


class WeeklyReviewOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    week_start_date: date
    status: str
    checklist_state: dict[str, bool]
    went_well: str | None = None
    stop_doing: str | None = None
    start_doing: str | None = None
    weekly_goals: list[WeeklyGoalItem] = Field(default_factory=list)
    ai_summary: str | None = None
    completed_at: datetime | None = None
    created_at: datetime
    updated_at: datetime


class WeeklyReviewHabitItemOut(BaseModel):
    habit_id: uuid.UUID
    title: str
    icon: str
    color: str
    cadence_type: str
    direction: str
    unit: str | None = None
    completed_periods: int
    scheduled_periods: int
    week_value: float
    week_target: float
    adherence_pct: float
    status: str
    current_streak: int
    streak_unit: Literal["days", "weeks"]


class WeeklyReviewHabitSummaryOut(BaseModel):
    week_start_date: date
    week_end_date: date
    active_habits_count: int = 0
    overall_adherence_pct: float = 0.0
    items: list[WeeklyReviewHabitItemOut] = Field(default_factory=list)


class ActiveQuarterSmartActionOut(BaseModel):
    goal_id: uuid.UUID
    goal_title: str
    is_domino: bool = False
    action: SmartActionItem
    is_stale: bool = False


class ActiveQuarterFocusOut(BaseModel):
    year: int
    quarter_number: int
    quarter_id: uuid.UUID
    theme: str | None = None
    notes: str | None = None
    review_date: date | None = None
    domino_goal: GoalOut | None = None
    primary_goal: GoalOut | None = None
    micro_goals: list[MicroGoalItem] = Field(default_factory=list)
    smart_actions: list[ActiveQuarterSmartActionOut] = Field(default_factory=list)
    stale_actions_count: int = 0
    total_smart_hours: float = 0.0
    weekly_hours_needed: float = 0.0
    weekly_hours_budget: float | None = None
    anti_failure_rule: AntiFailureRule | None = None


class WeeklyReviewSnapshotOut(BaseModel):
    review_id: uuid.UUID
    week_start_date: date
    overdue_tasks: list[TaskOut] = Field(default_factory=list)
    inbox_tasks: list[TaskOut] = Field(default_factory=list)
    today_tasks: list[TaskOut] = Field(default_factory=list)
    week_tasks: list[TaskOut] = Field(default_factory=list)
    unscheduled_home_tasks: list[TaskOut] = Field(default_factory=list)
    unscheduled_project_tasks: list[TaskOut] = Field(default_factory=list)
    waiting_for_tasks: list[TaskOut] = Field(default_factory=list)
    someday_maybe_tasks: list[TaskOut] = Field(default_factory=list)
    annual_goals: list[GoalOut] = Field(default_factory=list)
    completed_this_week_count: int = 0
    previous_week_goals: list[WeeklyGoalItem] = Field(default_factory=list)
    previous_week_review_id: uuid.UUID | None = None
    previous_week_start_date: date | None = None
    is_past_week: bool = False
    habit_summary: WeeklyReviewHabitSummaryOut | None = None
    active_quarter_focus: ActiveQuarterFocusOut | None = None
