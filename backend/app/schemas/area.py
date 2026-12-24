import uuid

from pydantic import BaseModel, ConfigDict, Field

from app.schemas.project import ProjectTreeOut


class AreaWithProjects(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str
    slug: str
    icon: str
    color: str
    sort_order: int
    task_count: int = 0
    projects: list[ProjectTreeOut] = Field(default_factory=list)
