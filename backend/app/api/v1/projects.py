import uuid

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session, joinedload

from app.core.database import get_db
from app.models.area import Area
from app.models.goal import Goal
from app.models.project import Project
from app.models.task import Task, TaskStatus
from app.schemas.project import ProjectCreate, ProjectOut, ProjectUpdate

router = APIRouter(prefix="/projects", tags=["projects"])

_CLOSED_STATUSES = (TaskStatus.DONE.value, TaskStatus.ARCHIVED.value)


def _get_project_task_counts(db: Session) -> dict[uuid.UUID, int]:
    return dict(
        db.execute(
            select(Task.project_id, func.count(Task.id))
            .where(Task.project_id.is_not(None), Task.status.not_in(_CLOSED_STATUSES))
            .group_by(Task.project_id)
        ).all()
    )


def _to_project_out(project: Project, task_count: int) -> ProjectOut:
    return ProjectOut(
        id=project.id,
        area_id=project.area_id,
        parent_id=project.parent_id,
        goal_id=project.goal_id,
        goal_title=project.goal.title if project.goal else None,
        name=project.name,
        color=project.color,
        is_archived=project.is_archived,
        sort_order=project.sort_order,
        task_count=task_count,
        created_at=project.created_at,
        updated_at=project.updated_at,
    )


@router.get("", response_model=list[ProjectOut])
def list_projects(
    area_id: uuid.UUID | None = Query(default=None),
    include_archived: bool = Query(default=False),
    db: Session = Depends(get_db),
) -> list[ProjectOut]:
    """List projects, optionally filtered by area_id."""
    stmt = (
        select(Project).options(joinedload(Project.goal)).order_by(Project.sort_order, Project.name)
    )
    if area_id is not None:
        stmt = stmt.where(Project.area_id == area_id)
    if not include_archived:
        stmt = stmt.where(Project.is_archived.is_(False))

    projects = db.scalars(stmt).all()
    counts = _get_project_task_counts(db)
    return [_to_project_out(p, counts.get(p.id, 0)) for p in projects]


@router.post("", response_model=ProjectOut, status_code=status.HTTP_201_CREATED)
def create_project(payload: ProjectCreate, db: Session = Depends(get_db)) -> ProjectOut:
    """Create a project or subproject."""
    area_id = payload.area_id
    if payload.parent_id is not None:
        parent = db.get(Project, payload.parent_id)
        if parent is None:
            raise HTTPException(status_code=404, detail="Parent project not found")
        if area_id is None:
            area_id = parent.area_id

    if area_id is None:
        raise HTTPException(
            status_code=422, detail="area_id is required when parent_id is not provided"
        )

    if db.get(Area, area_id) is None:
        raise HTTPException(status_code=404, detail="Area not found")
    if payload.goal_id is not None and db.get(Goal, payload.goal_id) is None:
        raise HTTPException(status_code=404, detail="Goal not found")

    project = Project(
        name=payload.name.strip(),
        area_id=area_id,
        parent_id=payload.parent_id,
        goal_id=payload.goal_id,
        color=payload.color,
        is_archived=payload.is_archived,
        sort_order=payload.sort_order,
    )
    db.add(project)
    db.commit()
    db.refresh(project)
    return _to_project_out(project, 0)


@router.patch("/{project_id}", response_model=ProjectOut)
def update_project(
    project_id: uuid.UUID, payload: ProjectUpdate, db: Session = Depends(get_db)
) -> ProjectOut:
    """Update project fields."""
    project = db.get(Project, project_id)
    if project is None:
        raise HTTPException(status_code=404, detail="Project not found")

    fields_set = payload.model_fields_set
    if "area_id" in fields_set and payload.area_id is not None:
        if db.get(Area, payload.area_id) is None:
            raise HTTPException(status_code=404, detail="Area not found")
        project.area_id = payload.area_id

    if "parent_id" in fields_set:
        if payload.parent_id is not None:
            if payload.parent_id == project.id:
                raise HTTPException(status_code=422, detail="Project cannot be its own parent")
            parent = db.get(Project, payload.parent_id)
            if parent is None:
                raise HTTPException(status_code=404, detail="Parent project not found")
        project.parent_id = payload.parent_id

    if "name" in fields_set and payload.name is not None:
        project.name = payload.name.strip()
    if "goal_id" in fields_set:
        if payload.goal_id is not None and db.get(Goal, payload.goal_id) is None:
            raise HTTPException(status_code=404, detail="Goal not found")
        project.goal_id = payload.goal_id
    if "color" in fields_set:
        project.color = payload.color
    if "is_archived" in fields_set and payload.is_archived is not None:
        project.is_archived = payload.is_archived
    if "sort_order" in fields_set and payload.sort_order is not None:
        project.sort_order = payload.sort_order

    db.commit()
    db.refresh(project)
    counts = _get_project_task_counts(db)
    return _to_project_out(project, counts.get(project.id, 0))


@router.delete("/{project_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_project(project_id: uuid.UUID, db: Session = Depends(get_db)) -> None:
    """Delete a project."""
    project = db.get(Project, project_id)
    if project is None:
        raise HTTPException(status_code=404, detail="Project not found")
    db.delete(project)
    db.commit()
