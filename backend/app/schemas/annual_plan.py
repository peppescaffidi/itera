import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field

from app.schemas.goal import GoalOut


class QuarterUpdate(BaseModel):
    theme: str | None = Field(default=None, max_length=255)
    notes: str | None = None


class QuarterOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    annual_plan_id: uuid.UUID
    quarter_number: int
    theme: str | None = None
    notes: str | None = None


class AnnualPlanUpdate(BaseModel):
    vision_3_5y: str | None = None
    retrospective: dict[str, str] | None = None
    money_no_object: str | None = None
    principles: str | None = None
    mission: str | None = None
    year_title: str | None = Field(default=None, max_length=255)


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
    quarters: list[QuarterOut] = Field(default_factory=list)
    goals: list[GoalOut] = Field(default_factory=list)
    created_at: datetime
    updated_at: datetime
