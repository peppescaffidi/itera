import uuid
from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.schemas.task import TaskOut

GoalType = Literal["milestone", "habit"]
GoalStatusType = Literal["active", "completed", "partial", "failed", "paused", "someday"]


class SmartActionItem(BaseModel):
    id: str = Field(..., min_length=1)
    text: str = Field(..., min_length=1)
    completed: bool = False
    due_date: date | None = None
    estimated_hours: float | None = Field(default=None, ge=0)
    is_specific_measurable: bool | None = None
    is_realistic: bool | None = None
    linked_task_id: uuid.UUID | None = None
    created_at: datetime | None = None
    updated_at: datetime | None = None


class GoalCreate(BaseModel):
    title: str = Field(..., min_length=1, max_length=255)
    description: str | None = None
    expected_outcome: str | None = None
    outcome_notes: str | None = None
    annual_plan_id: uuid.UUID | None = None
    year: int | None = Field(default=None, ge=2000, le=2100)
    quarter_id: uuid.UUID | None = None
    area_id: uuid.UUID | None = None
    goal_type: GoalType = "milestone"
    priority_order: int = 0
    is_domino: bool = False
    target_value: float | None = None
    current_value: float = Field(default=0.0, ge=0)
    unit: str | None = Field(default=None, max_length=64)
    deadline: date | None = None
    smart_actions: list[SmartActionItem] = Field(default_factory=list)
    status: GoalStatusType = "active"

    @field_validator("title")
    @classmethod
    def title_not_blank(cls, v: str) -> str:
        stripped = v.strip()
        if not stripped:
            raise ValueError("Title cannot be empty")
        return stripped


class GoalUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=255)
    description: str | None = None
    expected_outcome: str | None = None
    outcome_notes: str | None = None
    quarter_id: uuid.UUID | None = None
    area_id: uuid.UUID | None = None
    goal_type: GoalType | None = None
    priority_order: int | None = None
    is_domino: bool | None = None
    target_value: float | None = None
    current_value: float | None = Field(default=None, ge=0)
    unit: str | None = Field(default=None, max_length=64)
    deadline: date | None = None
    smart_actions: list[SmartActionItem] | None = None
    status: GoalStatusType | None = None

    @field_validator("title")
    @classmethod
    def title_not_blank(cls, v: str | None) -> str | None:
        if v is None:
            return v
        stripped = v.strip()
        if not stripped:
            raise ValueError("Title cannot be empty")
        return stripped


class GoalOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    annual_plan_id: uuid.UUID
    quarter_id: uuid.UUID | None = None
    quarter_number: int | None = None
    area_id: uuid.UUID | None = None
    area_name: str | None = None
    title: str
    description: str | None = None
    expected_outcome: str | None = None
    outcome_notes: str | None = None
    goal_type: str
    priority_order: int
    is_domino: bool = False
    target_value: float | None = None
    current_value: float
    unit: str | None = None
    deadline: date | None = None
    smart_actions: list[SmartActionItem] = Field(default_factory=list)
    status: str
    linked_projects_count: int = 0
    linked_tasks_count: int = 0
    completed_tasks_count: int = 0
    created_at: datetime
    updated_at: datetime


class GoalLinkedProjectOut(BaseModel):
    id: uuid.UUID
    name: str
    area_id: uuid.UUID | None = None
    area_name: str | None = None
    area_slug: str | None = None
    status: str
    tasks_total: int = 0
    tasks_done: int = 0


class GoalLinkedHabitOut(BaseModel):
    id: uuid.UUID
    title: str
    status: str
    frequency_type: str
    current_streak: int = 0


class GoalLinkedLeisureOut(BaseModel):
    id: uuid.UUID
    title: str
    category: str
    status: str
    creator: str | None = None
    rating: int | None = None


class GoalDetailOut(GoalOut):
    linked_projects: list[GoalLinkedProjectOut] = Field(default_factory=list)
    linked_tasks: list[TaskOut] = Field(default_factory=list)
    linked_habits: list[GoalLinkedHabitOut] = Field(default_factory=list)
    linked_leisure_items: list[GoalLinkedLeisureOut] = Field(default_factory=list)


class GoalReorderRequest(BaseModel):
    goal_ids: list[uuid.UUID] = Field(default_factory=list)


class SmartActionLinkTaskRequest(BaseModel):
    task_id: uuid.UUID | None = None


class SmartActionLinkTaskOut(BaseModel):
    goal: GoalDetailOut
    task: TaskOut
