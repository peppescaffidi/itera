import uuid
from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

GoalType = Literal["milestone", "habit"]
GoalStatusType = Literal["active", "completed", "paused"]


class SmartActionItem(BaseModel):
    id: str = Field(..., min_length=1)
    text: str = Field(..., min_length=1)
    completed: bool = False


class GoalCreate(BaseModel):
    title: str = Field(..., min_length=1, max_length=255)
    description: str | None = None
    annual_plan_id: uuid.UUID | None = None
    year: int | None = Field(default=None, ge=2000, le=2100)
    quarter_id: uuid.UUID | None = None
    area_id: uuid.UUID | None = None
    goal_type: GoalType = "milestone"
    priority_order: int = 0
    target_value: float | None = None
    current_value: float = 0.0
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
    quarter_id: uuid.UUID | None = None
    area_id: uuid.UUID | None = None
    goal_type: GoalType | None = None
    priority_order: int | None = None
    target_value: float | None = None
    current_value: float | None = None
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
    goal_type: str
    priority_order: int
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
