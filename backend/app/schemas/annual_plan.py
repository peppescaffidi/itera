import uuid
from datetime import date, datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

from app.schemas.goal import GoalOut, SmartActionItem


class WishItem(BaseModel):
    id: str = Field(..., min_length=1)
    text: str = Field(..., min_length=1)
    motivation: int = Field(..., ge=1, le=10)
    plus_one: str | None = None


class RetrospectiveAreaEntry(BaseModel):
    rating: int | None = Field(default=None, ge=1, le=5)
    went_well: str | None = None
    went_wrong: str | None = None
    lesson: str | None = None


class ObstacleItem(BaseModel):
    id: str = Field(..., min_length=1)
    title: str = Field(..., min_length=1)
    trigger: str | None = None
    countermeasure: str | None = None
    tool: str | None = None


class AntiFailureDayItem(BaseModel):
    day: int = Field(..., ge=1, le=7)
    respected: bool | None = None
    note: str | None = None


class AntiFailureRule(BaseModel):
    rule: str = Field(..., min_length=1)
    start_date: date | None = None
    days: list[AntiFailureDayItem] = Field(default_factory=list)


class NonNegotiableHabitSummary(BaseModel):
    id: uuid.UUID
    title: str
    current_streak: int
    adherence_30d: float
    today_status: str


class NonNegotiableItem(BaseModel):
    id: str = Field(..., min_length=1)
    rule: str = Field(..., min_length=1)
    area_id: uuid.UUID | None = None
    reason: str | None = None
    habit_id: uuid.UUID | None = None
    habit_summary: NonNegotiableHabitSummary | None = None


class AnnualGuidelines(BaseModel):
    work: str | None = None
    emotional: str | None = None
    finances: str | None = None
    health: str | None = None


class MicroGoalItem(BaseModel):
    id: str = Field(..., min_length=1)
    text: str = Field(..., min_length=1)
    metric: str | None = None
    completed: bool = False


class QuarterlyGoalAssessment(BaseModel):
    goal_id: uuid.UUID
    outcome: Literal["achieved", "partial", "missed"]
    obstacles: str | None = None
    next_action: str | None = None
    moved_to_quarter: int | None = Field(default=None, ge=1, le=4)
    moved_to_someday: bool = False


class QuarterlyReviewData(BaseModel):
    status: Literal["draft", "completed"] = "draft"
    completed_at: datetime | None = None
    free_writing: str | None = None
    goal_assessments: list[QuarterlyGoalAssessment] = Field(default_factory=list)
    wins: list[str] = Field(default_factory=list)
    challenges: list[str] = Field(default_factory=list)
    feelings_and_title_check: str | None = None
    mentors_and_vision: str | None = None


class QuarterlyReviewUpdateRequest(QuarterlyReviewData):
    apply_goal_moves: bool = False


class QuarterUpdate(BaseModel):
    theme: str | None = Field(default=None, max_length=255)
    notes: str | None = None
    primary_goal_id: uuid.UUID | None = None
    micro_goals: list[MicroGoalItem] | None = None
    weekly_hours_budget: float | None = Field(default=None, ge=0)
    review_date: date | None = None


class QuarterOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    annual_plan_id: uuid.UUID
    quarter_number: int
    theme: str | None = None
    notes: str | None = None
    primary_goal_id: uuid.UUID | None = None
    micro_goals: list[MicroGoalItem] = Field(default_factory=list)
    weekly_hours_budget: float | None = None
    review_date: date | None = None
    quarterly_review: QuarterlyReviewData | None = None
    total_smart_hours: float = 0.0
    weekly_hours_needed: float = 0.0
    goals_count: int = 0


class AnnualPlanUpdate(BaseModel):
    vision_3_5y: str | None = None
    retrospective: dict[str, str] | None = None
    money_no_object: str | None = None
    principles: str | None = None
    mission: str | None = None
    year_title: str | None = Field(default=None, max_length=255)
    wishes: list[WishItem] | None = None
    retrospective_areas: dict[str, RetrospectiveAreaEntry] | None = None
    top_lessons: list[str] | None = None
    obstacles: list[ObstacleItem] | None = None
    anti_failure_rule: AntiFailureRule | None = None
    principles_list: list[str] | None = None
    non_negotiables: list[NonNegotiableItem] | None = None
    guidelines: AnnualGuidelines | None = None


class AnnualPlanOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    year: int
    vision_3_5y: str | None = None
    retrospective: dict[str, str]
    money_no_object: str | None = None
    principles: str | None = None
    mission: str | None = None
    year_title: str | None = None
    wishes: list[WishItem] = Field(default_factory=list)
    retrospective_areas: dict[str, RetrospectiveAreaEntry] = Field(default_factory=dict)
    top_lessons: list[str] = Field(default_factory=list)
    obstacles: list[ObstacleItem] = Field(default_factory=list)
    anti_failure_rule: AntiFailureRule | None = None
    principles_list: list[str] = Field(default_factory=list)
    non_negotiables: list[NonNegotiableItem] = Field(default_factory=list)
    guidelines: AnnualGuidelines = Field(default_factory=AnnualGuidelines)
    quarters: list[QuarterOut] = Field(default_factory=list)
    goals: list[GoalOut] = Field(default_factory=list)
    created_at: datetime
    updated_at: datetime


class OnePagerChecklistItem(BaseModel):
    key: str
    label: str
    done: bool
    missing_detail: str | None = None


class OnePagerQuarterActionItem(BaseModel):
    goal_id: uuid.UUID
    goal_title: str
    is_domino: bool = False
    action: SmartActionItem


class OnePagerOut(BaseModel):
    year: int
    year_title: str | None = None
    mission: str | None = None
    vision_3_5y: str | None = None
    money_no_object: str | None = None
    quarters: list[QuarterOut] = Field(default_factory=list)
    active_quarter_number: int
    domino_goal: GoalOut | None = None
    goals: list[GoalOut] = Field(default_factory=list)
    someday_goals: list[GoalOut] = Field(default_factory=list)
    active_quarter_actions: list[OnePagerQuarterActionItem] = Field(default_factory=list)
    top_lessons: list[str] = Field(default_factory=list)
    obstacles: list[ObstacleItem] = Field(default_factory=list)
    anti_failure_rule: AntiFailureRule | None = None
    principles_list: list[str] = Field(default_factory=list)
    non_negotiables: list[NonNegotiableItem] = Field(default_factory=list)
    guidelines: AnnualGuidelines = Field(default_factory=AnnualGuidelines)
    if_plan_fails: dict[str, Any] = Field(default_factory=dict)
    readiness_checklist: list[OnePagerChecklistItem] = Field(default_factory=list)
    learnn_ai_prompt: str
    markdown: str
