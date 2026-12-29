import uuid
from datetime import UTC, datetime
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import delete, select, update
from sqlalchemy.orm import Session, joinedload

from app.core.config import settings
from app.core.database import get_db
from app.models.annual_plan import AnnualPlan, Quarter
from app.models.area import Area
from app.models.goal import Goal
from app.models.project import Project
from app.models.task import Task, TaskStatus
from app.models.wiki import WikiEntityLink
from app.schemas.goal import (
    GoalCreate,
    GoalDetailOut,
    GoalOut,
    GoalReorderRequest,
    GoalStatusType,
    GoalUpdate,
    SmartActionItem,
    SmartActionLinkTaskOut,
    SmartActionLinkTaskRequest,
)
from app.services.goals import (
    build_goal_detail_out,
    build_goals_out,
    enforce_domino_uniqueness,
    get_or_create_annual_plan,
    sync_smart_action_tasks_on_goal_update,
)
from app.services.task_completion import load_task_out

router = APIRouter(prefix="/goals", tags=["goals"])


def _load_goal_out(db: Session, goal_id: uuid.UUID) -> GoalOut:
    goal = db.scalar(
        select(Goal)
        .options(joinedload(Goal.quarter), joinedload(Goal.area))
        .where(Goal.id == goal_id)
    )
    if goal is None:
        raise HTTPException(status_code=404, detail="Goal not found")
    return build_goals_out(db, [goal])[0]


@router.get("", response_model=list[GoalOut])
def list_goals(
    year: int | None = Query(default=None),
    quarter_id: uuid.UUID | None = Query(default=None),
    area_id: uuid.UUID | None = Query(default=None),
    goal_type: str | None = Query(default=None),
    status_filter: GoalStatusType | None = Query(default=None, alias="status"),
    db: Session = Depends(get_db),
) -> list[GoalOut]:
    """List goals with optional filters and linked project/task counts."""
    stmt = (
        select(Goal)
        .options(joinedload(Goal.quarter), joinedload(Goal.area))
        .order_by(Goal.priority_order.asc(), Goal.created_at.asc())
    )
    if year is not None:
        stmt = stmt.join(AnnualPlan).where(AnnualPlan.year == year)
    if quarter_id is not None:
        stmt = stmt.where(Goal.quarter_id == quarter_id)
    if area_id is not None:
        stmt = stmt.where(Goal.area_id == area_id)
    if goal_type is not None:
        stmt = stmt.where(Goal.goal_type == goal_type)
    if status_filter is not None:
        stmt = stmt.where(Goal.status == status_filter)

    goals = db.scalars(stmt).all()
    return build_goals_out(db, goals)


@router.get("/{goal_id}", response_model=GoalDetailOut)
def get_goal_detail(goal_id: uuid.UUID, db: Session = Depends(get_db)) -> GoalDetailOut:
    """Get full goal details including active linked projects, tasks, habits, and leisure items."""
    goal = db.scalar(
        select(Goal)
        .options(joinedload(Goal.quarter), joinedload(Goal.area))
        .where(Goal.id == goal_id)
    )
    if goal is None:
        raise HTTPException(status_code=404, detail="Goal not found")
    return build_goal_detail_out(db, goal)


@router.post("", response_model=GoalOut, status_code=status.HTTP_201_CREATED)
def create_goal(payload: GoalCreate, db: Session = Depends(get_db)) -> GoalOut:
    """Create a new goal (resolving/creating AnnualPlan if annual_plan_id omitted)."""
    if payload.annual_plan_id is not None:
        if db.get(AnnualPlan, payload.annual_plan_id) is None:
            raise HTTPException(status_code=404, detail="AnnualPlan not found")
        annual_plan_id = payload.annual_plan_id
    else:
        target_year = payload.year or datetime.now(ZoneInfo(settings.app_timezone)).year
        annual_plan_id = get_or_create_annual_plan(db, target_year).id

    if payload.quarter_id is not None and db.get(Quarter, payload.quarter_id) is None:
        raise HTTPException(status_code=404, detail="Quarter not found")
    if payload.area_id is not None and db.get(Area, payload.area_id) is None:
        raise HTTPException(status_code=404, detail="Area not found")

    now = datetime.now(UTC)
    serialized_actions = [
        a.model_copy(
            update={
                "created_at": a.created_at or now,
                "updated_at": a.updated_at or now,
            }
        ).model_dump(mode="json")
        for a in payload.smart_actions
    ]

    goal = Goal(
        annual_plan_id=annual_plan_id,
        quarter_id=payload.quarter_id,
        area_id=payload.area_id,
        title=payload.title,
        description=payload.description,
        expected_outcome=payload.expected_outcome,
        outcome_notes=payload.outcome_notes,
        goal_type=payload.goal_type,
        priority_order=payload.priority_order,
        is_domino=payload.is_domino,
        target_value=payload.target_value,
        current_value=payload.current_value,
        unit=payload.unit,
        deadline=payload.deadline,
        smart_actions=serialized_actions,
        status=payload.status,
    )
    db.add(goal)
    db.flush()
    if payload.is_domino:
        enforce_domino_uniqueness(db, annual_plan_id, goal.id)
    db.commit()
    return _load_goal_out(db, goal.id)


@router.patch("/{goal_id}", response_model=GoalOut)
def update_goal(goal_id: uuid.UUID, payload: GoalUpdate, db: Session = Depends(get_db)) -> GoalOut:
    """Partially update a goal."""
    goal = db.get(Goal, goal_id)
    if goal is None:
        raise HTTPException(status_code=404, detail="Goal not found")

    fields_set = payload.model_fields_set

    if "quarter_id" in fields_set:
        if payload.quarter_id is not None and db.get(Quarter, payload.quarter_id) is None:
            raise HTTPException(status_code=404, detail="Quarter not found")
        goal.quarter_id = payload.quarter_id
    if "area_id" in fields_set:
        if payload.area_id is not None and db.get(Area, payload.area_id) is None:
            raise HTTPException(status_code=404, detail="Area not found")
        goal.area_id = payload.area_id
    if "title" in fields_set and payload.title is not None:
        goal.title = payload.title
    if "description" in fields_set:
        goal.description = payload.description
    if "expected_outcome" in fields_set:
        goal.expected_outcome = payload.expected_outcome
    if "outcome_notes" in fields_set:
        goal.outcome_notes = payload.outcome_notes
    if "goal_type" in fields_set and payload.goal_type is not None:
        goal.goal_type = payload.goal_type
    if "priority_order" in fields_set and payload.priority_order is not None:
        goal.priority_order = payload.priority_order
    if "is_domino" in fields_set and payload.is_domino is not None:
        goal.is_domino = payload.is_domino
        if payload.is_domino:
            enforce_domino_uniqueness(db, goal.annual_plan_id, goal.id)
    if "target_value" in fields_set:
        goal.target_value = payload.target_value
    if "current_value" in fields_set and payload.current_value is not None:
        goal.current_value = payload.current_value
    if "unit" in fields_set:
        goal.unit = payload.unit
    if "deadline" in fields_set:
        goal.deadline = payload.deadline
    if "smart_actions" in fields_set and payload.smart_actions is not None:
        goal.smart_actions = sync_smart_action_tasks_on_goal_update(
            db, goal.smart_actions or [], payload.smart_actions
        )
    if "status" in fields_set and payload.status is not None:
        goal.status = payload.status

    db.commit()
    return _load_goal_out(db, goal.id)


@router.post("/reorder", response_model=list[GoalOut])
def reorder_goals(payload: GoalReorderRequest, db: Session = Depends(get_db)) -> list[GoalOut]:
    """Atomically update priority_order (0..N-1) for the provided goal IDs."""
    if not payload.goal_ids:
        return []

    goals = db.scalars(
        select(Goal)
        .options(joinedload(Goal.quarter), joinedload(Goal.area))
        .where(Goal.id.in_(payload.goal_ids))
    ).all()
    by_id = {g.id: g for g in goals}
    ordered: list[Goal] = []
    for idx, gid in enumerate(payload.goal_ids):
        goal = by_id.get(gid)
        if goal is None:
            raise HTTPException(status_code=404, detail=f"Goal not found: {gid}")
        goal.priority_order = idx
        ordered.append(goal)

    db.commit()
    return build_goals_out(db, ordered)


@router.post(
    "/{goal_id}/smart-actions/{action_id}/link-task",
    response_model=SmartActionLinkTaskOut,
)
def link_smart_action_to_task(
    goal_id: uuid.UUID,
    action_id: str,
    payload: SmartActionLinkTaskRequest | None = None,
    db: Session = Depends(get_db),
) -> SmartActionLinkTaskOut:
    """Create a new GTD Task or link an existing Task to a Goal's SMART action."""
    goal = db.scalar(
        select(Goal)
        .options(joinedload(Goal.quarter), joinedload(Goal.area))
        .where(Goal.id == goal_id)
    )
    if goal is None:
        raise HTTPException(status_code=404, detail="Goal not found")

    raw_actions = list(goal.smart_actions or [])
    target_idx = next(
        (i for i, item in enumerate(raw_actions) if str(item.get("id")) == action_id),
        None,
    )
    if target_idx is None:
        raise HTTPException(status_code=404, detail="Smart action not found")

    action_item = SmartActionItem.model_validate(raw_actions[target_idx])
    req_task_id = payload.task_id if payload is not None else None

    if req_task_id is not None:
        task = db.get(Task, req_task_id)
        if task is None:
            raise HTTPException(status_code=404, detail="Task not found")
        if task.goal_id is None:
            task.goal_id = goal.id
        is_completed = task.status == TaskStatus.DONE.value
    else:
        estimated_minutes = (
            round(action_item.estimated_hours * 60)
            if action_item.estimated_hours is not None
            else None
        )
        task_status = (
            TaskStatus.DONE.value
            if action_item.completed
            else (
                TaskStatus.ACTIVE.value
                if (goal.area_id is not None or action_item.due_date is not None)
                else TaskStatus.INBOX.value
            )
        )
        task = Task(
            title=action_item.text[:255],
            goal_id=goal.id,
            area_id=goal.area_id,
            due_date=action_item.due_date,
            estimated_minutes=estimated_minutes,
            status=task_status,
            completed_at=datetime.now(UTC) if action_item.completed else None,
        )
        db.add(task)
        db.flush()
        is_completed = action_item.completed

    now = datetime.now(UTC)
    updated_action = action_item.model_copy(
        update={
            "linked_task_id": task.id,
            "completed": is_completed,
            "updated_at": now,
            "created_at": action_item.created_at or now,
        }
    )
    raw_actions[target_idx] = updated_action.model_dump(mode="json")
    goal.smart_actions = raw_actions

    db.commit()
    db.refresh(goal)
    return SmartActionLinkTaskOut(
        goal=build_goal_detail_out(db, goal),
        task=load_task_out(db, task),
    )


@router.delete("/{goal_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_goal(goal_id: uuid.UUID, db: Session = Depends(get_db)) -> None:
    """Delete a goal and unlink any projects/tasks/quarters referencing it."""
    goal = db.get(Goal, goal_id)
    if goal is None:
        raise HTTPException(status_code=404, detail="Goal not found")

    db.execute(
        update(Quarter).where(Quarter.primary_goal_id == goal_id).values(primary_goal_id=None)
    )
    db.execute(update(Project).where(Project.goal_id == goal_id).values(goal_id=None))
    db.execute(update(Task).where(Task.goal_id == goal_id).values(goal_id=None))
    db.execute(
        delete(WikiEntityLink).where(
            WikiEntityLink.entity_type == "goal",
            WikiEntityLink.entity_id == goal_id,
        )
    )
    db.delete(goal)
    db.commit()
