import uuid

from fastapi import APIRouter, Depends
from sqlalchemy import func, select
from sqlalchemy.orm import Session, joinedload

from app.core.database import get_db
from app.models.area import Area
from app.models.project import Project
from app.models.task import Task, TaskStatus
from app.schemas.area import AreaWithProjects
from app.schemas.project import ProjectTreeOut

router = APIRouter(prefix="/areas", tags=["areas"])

_CLOSED_STATUSES = (TaskStatus.DONE.value, TaskStatus.ARCHIVED.value)


@router.get("", response_model=list[AreaWithProjects])
def list_areas(db: Session = Depends(get_db)) -> list[AreaWithProjects]:
    """List all areas with nested projects/subprojects and active task counts."""
    areas = db.scalars(select(Area).order_by(Area.sort_order, Area.name)).all()
    projects = db.scalars(
        select(Project)
        .options(joinedload(Project.goal))
        .where(Project.is_archived.is_(False))
        .order_by(Project.sort_order, Project.name)
    ).all()

    area_counts = dict(
        db.execute(
            select(Task.area_id, func.count(Task.id))
            .where(Task.area_id.is_not(None), Task.status.not_in(_CLOSED_STATUSES))
            .group_by(Task.area_id)
        ).all()
    )
    project_counts = dict(
        db.execute(
            select(Task.project_id, func.count(Task.id))
            .where(Task.project_id.is_not(None), Task.status.not_in(_CLOSED_STATUSES))
            .group_by(Task.project_id)
        ).all()
    )

    nodes_by_id: dict[uuid.UUID, ProjectTreeOut] = {}
    for proj in projects:
        nodes_by_id[proj.id] = ProjectTreeOut(
            id=proj.id,
            area_id=proj.area_id,
            parent_id=proj.parent_id,
            goal_id=proj.goal_id,
            goal_title=proj.goal.title if proj.goal else None,
            name=proj.name,
            color=proj.color,
            is_archived=proj.is_archived,
            sort_order=proj.sort_order,
            task_count=project_counts.get(proj.id, 0),
            created_at=proj.created_at,
            updated_at=proj.updated_at,
            subprojects=[],
        )

    roots_by_area: dict[uuid.UUID, list[ProjectTreeOut]] = {area.id: [] for area in areas}
    for proj in projects:
        node = nodes_by_id[proj.id]
        if proj.parent_id and proj.parent_id in nodes_by_id:
            nodes_by_id[proj.parent_id].subprojects.append(node)
        elif proj.area_id in roots_by_area:
            roots_by_area[proj.area_id].append(node)

    return [
        AreaWithProjects(
            id=area.id,
            name=area.name,
            slug=area.slug,
            icon=area.icon,
            color=area.color,
            sort_order=area.sort_order,
            task_count=area_counts.get(area.id, 0),
            projects=roots_by_area.get(area.id, []),
        )
        for area in areas
    ]
