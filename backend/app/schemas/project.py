import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class ProjectBase(BaseModel):
    name: str = Field(..., min_length=1, max_length=150)
    area_id: uuid.UUID | None = None
    parent_id: uuid.UUID | None = None
    goal_id: uuid.UUID | None = None
    color: str | None = Field(default=None, max_length=20)
    is_archived: bool = False
    sort_order: int = 0


class ProjectCreate(ProjectBase):
    pass


class ProjectUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=150)
    area_id: uuid.UUID | None = None
    parent_id: uuid.UUID | None = None
    goal_id: uuid.UUID | None = None
    color: str | None = Field(default=None, max_length=20)
    is_archived: bool | None = None
    sort_order: int | None = None


class ProjectOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    area_id: uuid.UUID
    parent_id: uuid.UUID | None = None
    goal_id: uuid.UUID | None = None
    goal_title: str | None = None
    name: str
    color: str | None = None
    is_archived: bool
    sort_order: int
    task_count: int = 0
    created_at: datetime
    updated_at: datetime


class ProjectTreeOut(ProjectOut):
    subprojects: list["ProjectTreeOut"] = Field(default_factory=list)
