import uuid
from datetime import date, timedelta

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from app.core.database import get_db
from app.models.area import Area
from app.models.goal import Goal
from app.models.habit import (
    Habit,
    HabitCadence,
    HabitDirection,
    HabitLog,
    HabitStatus,
)
from app.models.place import Place
from app.models.project import Project
from app.models.task import Task, TaskStatus
from app.schemas.habit import (
    HabitCreate,
    HabitCreateTaskRequest,
    HabitDetailOut,
    HabitFreezeCreate,
    HabitHistoryOut,
    HabitLogCreate,
    HabitLogMutationOut,
    HabitOut,
    HabitTodaySummaryOut,
    HabitUpdate,
)
from app.schemas.task import RecurrenceRule, TaskOut
from app.services.activity_logger import (
    log_habit_frozen,
    log_habit_log_deleted,
    log_habit_logged,
    log_habit_unlogged,
    log_task_created,
    schedule_daily_note_sync,
)
from app.services.habits import (
    HabitConflictError,
    HabitValidationError,
    apply_habit_freeze,
    apply_status_transition,
    build_habit_out,
    build_habits_out,
    build_history_cells,
    to_habit_log_out,
    today_local,
    upsert_habit_log,
)
from app.services.recurrence import compute_first_occurrence, normalize_recurrence_rule
from app.services.task_completion import load_task_out, to_task_out

router = APIRouter(prefix="/habits", tags=["habits"])


def _load_habit_or_404(db: Session, habit_id: uuid.UUID) -> Habit:
    habit = db.scalar(
        select(Habit)
        .options(
            joinedload(Habit.area),
            joinedload(Habit.goal),
            joinedload(Habit.linked_project),
        )
        .where(Habit.id == habit_id)
    )
    if habit is None:
        raise HTTPException(status_code=404, detail="Habit not found")
    return habit


def _validate_links(
    db: Session,
    *,
    area_id: uuid.UUID | None,
    goal_id: uuid.UUID | None,
    linked_project_id: uuid.UUID | None,
) -> uuid.UUID | None:
    resolved_area_id = area_id
    if linked_project_id is not None:
        project = db.get(Project, linked_project_id)
        if project is None:
            raise HTTPException(status_code=404, detail="Project not found")
        if resolved_area_id is None:
            resolved_area_id = project.area_id
    if resolved_area_id is not None and db.get(Area, resolved_area_id) is None:
        raise HTTPException(status_code=404, detail="Area not found")
    if goal_id is not None and db.get(Goal, goal_id) is None:
        raise HTTPException(status_code=404, detail="Goal not found")
    return resolved_area_id


@router.get("", response_model=list[HabitOut])
def list_habits(
    status_filter: HabitStatus | None = Query(default=None, alias="status"),
    area_id: uuid.UUID | None = Query(default=None),
    goal_id: uuid.UUID | None = Query(default=None),
    cadence_type: HabitCadence | None = Query(default=None),
    include_archived: bool = Query(default=False),
    reference_date: date | None = Query(default=None),
    db: Session = Depends(get_db),
) -> list[HabitOut]:
    """List habits with computed streaks, today status, and recent 7-day history."""
    stmt = (
        select(Habit)
        .options(
            joinedload(Habit.area),
            joinedload(Habit.goal),
            joinedload(Habit.linked_project),
        )
        .order_by(Habit.sort_order.asc(), Habit.created_at.asc())
    )
    if status_filter is not None:
        stmt = stmt.where(Habit.status == status_filter.value)
    elif not include_archived:
        stmt = stmt.where(Habit.status != HabitStatus.ARCHIVED.value)

    if area_id is not None:
        stmt = stmt.where(Habit.area_id == area_id)
    if goal_id is not None:
        stmt = stmt.where(Habit.goal_id == goal_id)
    if cadence_type is not None:
        stmt = stmt.where(Habit.cadence_type == cadence_type.value)

    habits = db.scalars(stmt).all()
    return build_habits_out(db, habits, reference_date=reference_date)


@router.get("/today", response_model=HabitTodaySummaryOut)
def get_today_habits(
    reference_date: date | None = Query(default=None),
    db: Session = Depends(get_db),
) -> HabitTodaySummaryOut:
    """Return active habits and today's summary counts."""
    today = reference_date or today_local()
    habits = db.scalars(
        select(Habit)
        .options(
            joinedload(Habit.area),
            joinedload(Habit.goal),
            joinedload(Habit.linked_project),
        )
        .where(Habit.status == HabitStatus.ACTIVE.value)
        .order_by(Habit.sort_order.asc(), Habit.created_at.asc())
    ).all()

    items = build_habits_out(db, habits, reference_date=today)
    due_today_count = sum(
        1 for h in items if h.today_status not in {"rest", "paused", "future"}
    )
    completed_today_count = sum(
        1
        for h in items
        if (
            h.current_period_status == "completed"
            if h.cadence_type == HabitCadence.WEEKLY
            else h.today_status == "completed"
        )
    )
    at_risk_streak_count = sum(
        1
        for h in items
        if (
            h.current_streak > 0
            and h.current_period_status in {"pending", "partial", "in_progress"}
        )
        or h.can_freeze_previous_period
    )
    return HabitTodaySummaryOut(
        date=today,
        due_today_count=due_today_count,
        completed_today_count=completed_today_count,
        at_risk_streak_count=at_risk_streak_count,
        habits=items,
    )


@router.post("", response_model=HabitOut, status_code=status.HTTP_201_CREATED)
def create_habit(payload: HabitCreate, db: Session = Depends(get_db)) -> HabitOut:
    """Create a new tracked habit."""
    resolved_area_id = _validate_links(
        db,
        area_id=payload.area_id,
        goal_id=payload.goal_id,
        linked_project_id=payload.linked_project_id,
    )
    today = today_local()
    habit = Habit(
        title=payload.title,
        description=payload.description,
        icon=payload.icon,
        color=payload.color,
        cadence_type=payload.cadence_type.value,
        target_weekdays=payload.target_weekdays,
        metric_type=payload.metric_type.value,
        direction=payload.direction.value,
        target_value=payload.target_value,
        unit=payload.unit,
        status=HabitStatus.ACTIVE.value,
        paused_intervals=[],
        freeze_allowance_per_month=payload.freeze_allowance_per_month,
        start_date=payload.start_date or today,
        area_id=resolved_area_id,
        goal_id=payload.goal_id,
        linked_project_id=payload.linked_project_id,
        health_metric_key=payload.health_metric_key,
        sort_order=payload.sort_order,
    )
    db.add(habit)
    db.commit()
    loaded = _load_habit_or_404(db, habit.id)
    return build_habit_out(db, loaded, reference_date=today)


@router.get("/{habit_id}", response_model=HabitDetailOut)
def get_habit(
    habit_id: uuid.UUID,
    reference_date: date | None = Query(default=None),
    db: Session = Depends(get_db),
) -> HabitDetailOut:
    """Get full habit details including linked tasks and recent logs."""
    habit = _load_habit_or_404(db, habit_id)
    today = reference_date or today_local()
    base = build_habit_out(db, habit, reference_date=today)

    linked_tasks = db.scalars(
        select(Task)
        .options(
            joinedload(Task.area),
            joinedload(Task.project),
            joinedload(Task.goal),
            joinedload(Task.habit),
            joinedload(Task.place).joinedload(Place.area),
        )
        .where(Task.habit_id == habit.id)
        .order_by(Task.status.asc(), Task.due_date.asc().nulls_last(), Task.created_at.desc())
    ).all()

    recent_logs = db.scalars(
        select(HabitLog)
        .options(joinedload(HabitLog.task))
        .where(HabitLog.habit_id == habit.id)
        .order_by(HabitLog.log_date.desc(), HabitLog.created_at.desc())
        .limit(50)
    ).all()

    return HabitDetailOut(
        **base.model_dump(),
        linked_tasks=[to_task_out(t) for t in linked_tasks],
        recent_logs=[to_habit_log_out(log) for log in recent_logs],
    )


@router.patch("/{habit_id}", response_model=HabitOut)
def update_habit(
    habit_id: uuid.UUID,
    payload: HabitUpdate,
    db: Session = Depends(get_db),
) -> HabitOut:
    """Partially update a habit, handling pause/resume intervals and validation."""
    habit = _load_habit_or_404(db, habit_id)
    fields_set = payload.model_fields_set
    today = today_local()

    new_area_id = payload.area_id if "area_id" in fields_set else habit.area_id
    new_goal_id = payload.goal_id if "goal_id" in fields_set else habit.goal_id
    new_project_id = (
        payload.linked_project_id if "linked_project_id" in fields_set else habit.linked_project_id
    )
    if "linked_project_id" in fields_set and payload.linked_project_id is not None:
        project = db.get(Project, payload.linked_project_id)
        if project is None:
            raise HTTPException(status_code=404, detail="Project not found")
        if "area_id" not in fields_set and new_area_id is None:
            new_area_id = project.area_id
    if "area_id" in fields_set and new_area_id is not None and db.get(Area, new_area_id) is None:
        raise HTTPException(status_code=404, detail="Area not found")
    if "goal_id" in fields_set and new_goal_id is not None and db.get(Goal, new_goal_id) is None:
        raise HTTPException(status_code=404, detail="Goal not found")

    effective_cadence = (
        payload.cadence_type.value
        if "cadence_type" in fields_set and payload.cadence_type is not None
        else habit.cadence_type
    )
    effective_weekdays = (
        payload.target_weekdays if "target_weekdays" in fields_set else habit.target_weekdays
    )
    if effective_cadence == HabitCadence.WEEKDAYS.value:
        if not effective_weekdays:
            raise HTTPException(
                status_code=422,
                detail="target_weekdays must be a non-empty list when cadence_type is 'weekdays'",
            )
    else:
        effective_weekdays = None

    effective_direction = (
        payload.direction.value
        if "direction" in fields_set and payload.direction is not None
        else habit.direction
    )
    effective_target = (
        payload.target_value
        if "target_value" in fields_set and payload.target_value is not None
        else habit.target_value
    )
    if effective_direction == HabitDirection.AT_LEAST.value and effective_target <= 0:
        raise HTTPException(
            status_code=422, detail="target_value must be > 0 when direction is 'at_least'"
        )
    if effective_direction == HabitDirection.AT_MOST.value and effective_target < 0:
        raise HTTPException(
            status_code=422, detail="target_value must be >= 0 when direction is 'at_most'"
        )

    if "title" in fields_set and payload.title is not None:
        habit.title = payload.title
    if "description" in fields_set:
        habit.description = payload.description
    if "icon" in fields_set and payload.icon is not None:
        habit.icon = payload.icon
    if "color" in fields_set and payload.color is not None:
        habit.color = payload.color
    if "cadence_type" in fields_set and payload.cadence_type is not None:
        habit.cadence_type = effective_cadence
    habit.target_weekdays = effective_weekdays
    if "metric_type" in fields_set and payload.metric_type is not None:
        habit.metric_type = payload.metric_type.value
    if "direction" in fields_set and payload.direction is not None:
        habit.direction = effective_direction
    if "target_value" in fields_set and payload.target_value is not None:
        habit.target_value = effective_target
    if "unit" in fields_set:
        habit.unit = payload.unit
    if (
        "freeze_allowance_per_month" in fields_set
        and payload.freeze_allowance_per_month is not None
    ):
        habit.freeze_allowance_per_month = payload.freeze_allowance_per_month
    if "start_date" in fields_set and payload.start_date is not None:
        habit.start_date = payload.start_date
    if "area_id" in fields_set or "linked_project_id" in fields_set:
        habit.area_id = new_area_id
    if "goal_id" in fields_set:
        habit.goal_id = new_goal_id
    if "linked_project_id" in fields_set:
        habit.linked_project_id = new_project_id
    if "health_metric_key" in fields_set:
        habit.health_metric_key = payload.health_metric_key
    if "sort_order" in fields_set and payload.sort_order is not None:
        habit.sort_order = payload.sort_order
    if "status" in fields_set and payload.status is not None:
        apply_status_transition(habit, payload.status, today)

    db.commit()
    loaded = _load_habit_or_404(db, habit.id)
    return build_habit_out(db, loaded, reference_date=today)


@router.delete("/{habit_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_habit(habit_id: uuid.UUID, db: Session = Depends(get_db)) -> None:
    """Delete a habit and its logs."""
    habit = db.get(Habit, habit_id)
    if habit is None:
        raise HTTPException(status_code=404, detail="Habit not found")
    db.delete(habit)
    db.commit()


@router.get("/{habit_id}/logs", response_model=HabitHistoryOut)
def get_habit_logs(
    habit_id: uuid.UUID,
    start_date: date | None = Query(default=None),
    end_date: date | None = Query(default=None),
    db: Session = Depends(get_db),
) -> HabitHistoryOut:
    """Return daily heatmap cells and raw logs for a date range."""
    habit = _load_habit_or_404(db, habit_id)
    today = today_local()
    resolved_end = end_date or today
    resolved_start = start_date or (resolved_end - timedelta(days=89))
    if resolved_start > resolved_end:
        raise HTTPException(status_code=422, detail="start_date must be <= end_date")

    # For weekly habits, include logs from the Monday of resolved_start's week
    query_start = (
        resolved_start - timedelta(days=resolved_start.weekday())
        if habit.cadence_type == HabitCadence.WEEKLY.value
        else resolved_start
    )
    query_end = (
        resolved_end + timedelta(days=6 - resolved_end.weekday())
        if habit.cadence_type == HabitCadence.WEEKLY.value
        else resolved_end
    )

    logs = db.scalars(
        select(HabitLog)
        .options(joinedload(HabitLog.task))
        .where(
            HabitLog.habit_id == habit.id,
            HabitLog.log_date >= query_start,
            HabitLog.log_date <= query_end,
        )
        .order_by(HabitLog.log_date.desc(), HabitLog.created_at.desc())
    ).all()

    cells = build_history_cells(habit, logs, resolved_start, resolved_end, today)
    range_logs = [log for log in logs if resolved_start <= log.log_date <= resolved_end]

    return HabitHistoryOut(
        habit_id=habit.id,
        start_date=resolved_start,
        end_date=resolved_end,
        cadence_type=HabitCadence(habit.cadence_type),
        direction=HabitDirection(habit.direction),
        target_value=float(habit.target_value),
        unit=habit.unit,
        cells=cells,
        logs=[to_habit_log_out(log) for log in range_logs],
    )


@router.post(
    "/{habit_id}/logs",
    response_model=HabitLogMutationOut,
    status_code=status.HTTP_201_CREATED,
)
def log_habit_entry(
    habit_id: uuid.UUID,
    payload: HabitLogCreate,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
) -> HabitLogMutationOut:
    """Log, increment, set, or uncheck a habit entry."""
    habit = _load_habit_or_404(db, habit_id)
    today = today_local()
    log = upsert_habit_log(db, habit, payload, today)
    if log is not None:
        log_habit_logged(db, habit, log, source="web")
    else:
        log_habit_unlogged(db, habit, log_date=payload.log_date or today, source="web")
    db.commit()
    schedule_daily_note_sync(background_tasks)

    log_out = None
    if log is not None:
        loaded_log = db.scalar(
            select(HabitLog).options(joinedload(HabitLog.task)).where(HabitLog.id == log.id)
        )
        if loaded_log is not None:
            log_out = to_habit_log_out(loaded_log)

    return HabitLogMutationOut(
        habit=build_habit_out(db, habit, reference_date=today),
        log=log_out,
    )


@router.delete("/{habit_id}/logs/{log_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_habit_log(
    habit_id: uuid.UUID,
    log_id: uuid.UUID,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
) -> None:
    """Delete a specific habit log entry."""
    log = db.get(HabitLog, log_id)
    if log is None or log.habit_id != habit_id:
        raise HTTPException(status_code=404, detail="Habit log not found")
    habit = db.get(Habit, habit_id)
    log_date = log.log_date
    db.delete(log)
    if habit is not None:
        log_habit_log_deleted(db, habit, log_date=log_date, source="web")
    db.commit()
    schedule_daily_note_sync(background_tasks)


@router.post(
    "/{habit_id}/freeze",
    response_model=HabitLogMutationOut,
    status_code=status.HTTP_201_CREATED,
)
def freeze_habit_streak(
    habit_id: uuid.UUID,
    payload: HabitFreezeCreate,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
) -> HabitLogMutationOut:
    """Apply a monthly streak freeze to a missed date or week."""
    habit = _load_habit_or_404(db, habit_id)
    today = today_local()
    try:
        freeze_log = apply_habit_freeze(db, habit, payload, today)
    except HabitValidationError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except HabitConflictError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc

    log_habit_frozen(db, habit, freeze_date=freeze_log.log_date, source="web")
    db.commit()
    schedule_daily_note_sync(background_tasks)
    db.refresh(freeze_log)
    return HabitLogMutationOut(
        habit=build_habit_out(db, habit, reference_date=today),
        log=to_habit_log_out(freeze_log),
    )


@router.post(
    "/{habit_id}/create-task",
    response_model=TaskOut,
    status_code=status.HTTP_201_CREATED,
)
def create_linked_task(
    habit_id: uuid.UUID,
    payload: HabitCreateTaskRequest,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
) -> TaskOut:
    """Create a recurring GTD task linked to this habit."""
    habit = _load_habit_or_404(db, habit_id)
    today = today_local()

    if habit.cadence_type == HabitCadence.WEEKDAYS.value:
        raw_rule = RecurrenceRule(
            frequency="weekdays",
            interval=1,
            weekdays=sorted(habit.target_weekdays or []),
        )
    elif habit.cadence_type == HabitCadence.WEEKLY.value:
        raw_rule = RecurrenceRule(frequency="weekly", interval=1)
    else:
        raw_rule = RecurrenceRule(frequency="daily", interval=1)

    due_date = payload.due_date or compute_first_occurrence(raw_rule, today) or today
    normalized_rule = normalize_recurrence_rule(raw_rule, due_date)

    task = Task(
        title=(payload.title.strip() if payload.title else habit.title),
        status=TaskStatus.ACTIVE.value,
        priority=payload.priority,
        due_date=due_date,
        due_time=payload.due_time,
        estimated_minutes=payload.estimated_minutes,
        area_id=habit.area_id,
        project_id=habit.linked_project_id,
        goal_id=habit.goal_id,
        habit_id=habit.id,
        recurrence_rule=normalized_rule.model_dump(mode="json"),
    )
    db.add(task)
    db.flush()
    log_task_created(db, task, source="web")
    db.commit()
    schedule_daily_note_sync(background_tasks)
    return load_task_out(db, task)
