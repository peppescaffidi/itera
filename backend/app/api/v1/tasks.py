import uuid
from datetime import UTC, date, datetime, timedelta
from typing import Literal

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query, status
from sqlalchemy import and_, func, or_, select
from sqlalchemy.orm import Session, joinedload

from app.core.database import get_db
from app.core.extensions import get_task_query_options
from app.models.area import Area
from app.models.goal import Goal
from app.models.habit import Habit
from app.models.location import LocationVisit
from app.models.place import Place
from app.models.project import Project
from app.models.task import Task, TaskStatus
from app.schemas.task import (
    ParsePreviewOut,
    QuickAddRequest,
    QuickAddResponse,
    RecurrenceRule,
    TaskCountsOut,
    TaskCreate,
    TaskOut,
    TaskUpdate,
)
from app.services.activity_logger import (
    log_task_completed,
    log_task_created,
    log_task_deleted,
    log_task_postponed,
    log_task_reopened,
    log_task_rescheduled,
    log_task_status_changed,
    log_task_updated,
    schedule_daily_note_sync,
)
from app.services.goal_sync import (
    clear_smart_action_links_for_task,
    sync_goal_smart_actions_for_task,
)
from app.services.habits import remove_habit_logs_on_task_reopen, sync_habit_logs_on_task_done
from app.services.quick_parser import AreaRef, PlaceRef, ProjectRef, QuickAddParser
from app.services.recurrence import (
    compute_first_occurrence,
    normalize_recurrence_rule,
)
from app.services.task_completion import (
    load_task_out as _load_task_out,
)
from app.services.task_completion import (
    mark_task_done,
    reopen_task,
    resolve_task_location,  # noqa: F401
)
from app.services.task_completion import (
    to_task_out as _to_task_out,
)
from app.services.task_completion import (
    today_local as _today_local,
)

router = APIRouter(prefix="/tasks", tags=["tasks"])

TaskViewType = Literal[
    "inbox",
    "today",
    "upcoming",
    "overdue",
    "waiting_for",
    "someday_maybe",
    "unscheduled",
    "completed",
    "all",
]

_ACTIVE_OPEN_STATUSES = (TaskStatus.INBOX.value, TaskStatus.ACTIVE.value)
_CLOSED_STATUSES = (TaskStatus.DONE.value, TaskStatus.ARCHIVED.value)


def _build_parser(db: Session, reference_date: date | None = None) -> QuickAddParser:
    areas = db.scalars(select(Area).order_by(Area.sort_order, Area.name)).all()
    projects = db.scalars(
        select(Project).where(Project.is_archived.is_(False)).order_by(Project.sort_order)
    ).all()
    places = db.scalars(
        select(Place).where(Place.is_archived.is_(False)).order_by(Place.name)
    ).all()
    return QuickAddParser(
        areas=[AreaRef(id=a.id, name=a.name, slug=a.slug) for a in areas],
        projects=[
            ProjectRef(id=p.id, name=p.name, area_id=p.area_id, parent_id=p.parent_id)
            for p in projects
        ],
        places=[
            PlaceRef(
                id=pl.id,
                name=pl.name,
                slug=pl.slug,
                monogram=pl.monogram,
                area_id=pl.area_id,
            )
            for pl in places
        ],
        reference_date=reference_date or _today_local(),
    )


@router.get("/counts", response_model=TaskCountsOut)
def get_task_counts(db: Session = Depends(get_db)) -> TaskCountsOut:
    """Return task counts for sidebar badges."""
    today = _today_local()
    upcoming_end = today + timedelta(days=7)

    inbox = db.scalar(select(func.count(Task.id)).where(Task.status == TaskStatus.INBOX.value)) or 0
    today_count = (
        db.scalar(
            select(func.count(Task.id)).where(
                Task.status.in_(_ACTIVE_OPEN_STATUSES),
                Task.due_date.is_not(None),
                Task.due_date <= today,
            )
        )
        or 0
    )
    overdue = (
        db.scalar(
            select(func.count(Task.id)).where(
                Task.status.in_(_ACTIVE_OPEN_STATUSES),
                Task.due_date.is_not(None),
                Task.due_date < today,
            )
        )
        or 0
    )
    upcoming = (
        db.scalar(
            select(func.count(Task.id)).where(
                Task.status.in_(_ACTIVE_OPEN_STATUSES),
                Task.due_date.is_not(None),
                Task.due_date >= today,
                Task.due_date <= upcoming_end,
            )
        )
        or 0
    )
    waiting_for = (
        db.scalar(select(func.count(Task.id)).where(Task.status == TaskStatus.WAITING_FOR.value))
        or 0
    )
    someday_maybe = (
        db.scalar(select(func.count(Task.id)).where(Task.status == TaskStatus.SOMEDAY_MAYBE.value))
        or 0
    )
    geolocated_open = (
        db.scalar(
            select(func.count(Task.id)).where(
                Task.status.not_in(_CLOSED_STATUSES),
                or_(
                    Task.place_id.is_not(None),
                    and_(Task.location_lat.is_not(None), Task.location_lng.is_not(None)),
                ),
            )
        )
        or 0
    )
    pending_visits = (
        db.scalar(
            select(func.count(LocationVisit.id))
            .join(Task, LocationVisit.task_id == Task.id)
            .where(
                LocationVisit.status == "pending",
                Task.status.not_in(_CLOSED_STATUSES),
            )
        )
        or 0
    )

    return TaskCountsOut(
        inbox=inbox,
        today=today_count,
        overdue=overdue,
        upcoming=upcoming,
        waiting_for=waiting_for,
        someday_maybe=someday_maybe,
        geolocated_open=geolocated_open,
        pending_visits=pending_visits,
    )


@router.get("", response_model=list[TaskOut])
def list_tasks(
    view: TaskViewType | None = Query(default=None),
    area_id: uuid.UUID | None = Query(default=None),
    project_id: uuid.UUID | None = Query(default=None),
    goal_id: uuid.UUID | None = Query(default=None),
    habit_id: uuid.UUID | None = Query(default=None),
    place_id: uuid.UUID | None = Query(default=None),
    has_location: bool | None = Query(default=None),
    priority: int | None = Query(default=None, ge=1, le=4),
    status_filter: str | None = Query(default=None, alias="status"),
    q: str | None = Query(default=None),
    start_date: date | None = Query(default=None),
    end_date: date | None = Query(default=None),
    db: Session = Depends(get_db),
) -> list[TaskOut]:
    """List tasks filtered by GTD view, area, project, goal, place, location, priority, or text."""
    today = _today_local()
    stmt = select(Task).options(
        joinedload(Task.area),
        joinedload(Task.project),
        joinedload(Task.goal),
        joinedload(Task.habit),
        joinedload(Task.place).joinedload(Place.area),
        *get_task_query_options(),
    )

    if view == "inbox":
        stmt = stmt.where(Task.status == TaskStatus.INBOX.value)
    elif view == "today":
        stmt = stmt.where(
            Task.status.in_(_ACTIVE_OPEN_STATUSES),
            Task.due_date.is_not(None),
            Task.due_date <= today,
        )
    elif view == "overdue":
        stmt = stmt.where(
            Task.status.in_(_ACTIVE_OPEN_STATUSES),
            Task.due_date.is_not(None),
            Task.due_date < today,
        )
    elif view == "upcoming":
        range_start = start_date if start_date is not None else today
        range_end = end_date if end_date is not None else (today + timedelta(days=7))
        stmt = stmt.where(
            Task.status.in_(_ACTIVE_OPEN_STATUSES),
            Task.due_date.is_not(None),
            Task.due_date >= range_start,
            Task.due_date <= range_end,
        )
    elif view == "waiting_for":
        stmt = stmt.where(Task.status == TaskStatus.WAITING_FOR.value)
    elif view == "someday_maybe":
        stmt = stmt.where(Task.status == TaskStatus.SOMEDAY_MAYBE.value)
    elif view == "unscheduled":
        stmt = stmt.where(Task.due_date.is_(None), Task.status.not_in(_CLOSED_STATUSES))
    elif view == "completed":
        stmt = stmt.where(Task.status == TaskStatus.DONE.value)
    elif view == "all":
        stmt = stmt.where(Task.status != TaskStatus.ARCHIVED.value)

    if area_id is not None:
        stmt = stmt.where(Task.area_id == area_id)
    if project_id is not None:
        stmt = stmt.where(Task.project_id == project_id)
    if goal_id is not None:
        stmt = stmt.where(Task.goal_id == goal_id)
    if habit_id is not None:
        stmt = stmt.where(Task.habit_id == habit_id)
    if place_id is not None:
        stmt = stmt.where(Task.place_id == place_id)
    if has_location is True:
        stmt = stmt.where(
            or_(
                Task.place_id.is_not(None),
                and_(Task.location_lat.is_not(None), Task.location_lng.is_not(None)),
            )
        )
    elif has_location is False:
        stmt = stmt.where(
            and_(
                Task.place_id.is_(None),
                or_(Task.location_lat.is_(None), Task.location_lng.is_(None)),
            )
        )
    if priority is not None:
        stmt = stmt.where(Task.priority == priority)
    if status_filter is not None:
        stmt = stmt.where(Task.status == status_filter)
    elif view is None and (
        area_id is not None or project_id is not None or goal_id is not None or habit_id is not None
    ):
        stmt = stmt.where(Task.status.not_in(_CLOSED_STATUSES))

    if q:
        pattern = f"%{q.strip()}%"
        stmt = stmt.where(or_(Task.title.ilike(pattern), Task.description.ilike(pattern)))

    if view == "completed":
        stmt = stmt.order_by(Task.completed_at.desc(), Task.updated_at.desc())
    else:
        stmt = stmt.order_by(
            Task.due_date.asc().nulls_last(),
            Task.due_time.asc().nulls_last(),
            Task.priority.asc(),
            Task.estimated_minutes.asc().nulls_last(),
            Task.created_at.desc(),
        )

    tasks = db.scalars(stmt).all()
    return [_to_task_out(t) for t in tasks]


def _prepare_recurrence(
    rule: RecurrenceRule | None, due_date: date | None, reference_date: date
) -> tuple[date | None, dict | None]:
    if rule is None:
        return due_date, None
    resolved_due = (
        due_date if due_date is not None else compute_first_occurrence(rule, reference_date)
    )
    normalized = normalize_recurrence_rule(rule, resolved_due or reference_date)
    return resolved_due, normalized.model_dump(mode="json")


@router.post("", response_model=TaskOut, status_code=status.HTTP_201_CREATED)
def create_task(
    payload: TaskCreate,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
) -> TaskOut:
    """Create a structured task."""
    place: Place | None = None
    if payload.place_id is not None:
        place = db.get(Place, payload.place_id)
        if place is None:
            raise HTTPException(status_code=404, detail="Place not found")

    area_id = payload.area_id
    if payload.project_id is not None:
        project = db.get(Project, payload.project_id)
        if project is None:
            raise HTTPException(status_code=404, detail="Project not found")
        area_id = project.area_id
    elif area_id is not None:
        if db.get(Area, area_id) is None:
            raise HTTPException(status_code=404, detail="Area not found")
    elif place is not None and place.area_id is not None:
        area_id = place.area_id

    if payload.goal_id is not None and db.get(Goal, payload.goal_id) is None:
        raise HTTPException(status_code=404, detail="Goal not found")
    if payload.habit_id is not None and db.get(Habit, payload.habit_id) is None:
        raise HTTPException(status_code=404, detail="Habit not found")

    today = _today_local()
    due_date, recurrence_rule_json = _prepare_recurrence(
        payload.recurrence_rule, payload.due_date, today
    )

    if payload.status is not None:
        task_status = payload.status
    elif (
        area_id is not None
        or payload.project_id is not None
        or due_date is not None
        or payload.place_id is not None
        or payload.location_lat is not None
    ):
        task_status = TaskStatus.ACTIVE.value
    else:
        task_status = TaskStatus.INBOX.value

    completed_at = datetime.now(UTC) if task_status == TaskStatus.DONE.value else None

    task = Task(
        title=payload.title,
        description=payload.description,
        status=task_status,
        priority=payload.priority,
        due_date=due_date,
        due_time=payload.due_time,
        estimated_minutes=payload.estimated_minutes,
        area_id=area_id,
        project_id=payload.project_id,
        goal_id=payload.goal_id,
        habit_id=payload.habit_id,
        place_id=payload.place_id,
        location_name=payload.location_name,
        location_address=payload.location_address,
        location_lat=payload.location_lat,
        location_lng=payload.location_lng,
        location_radius_meters=payload.location_radius_meters,
        location_monogram=payload.location_monogram,
        recurrence_rule=recurrence_rule_json,
        completed_at=completed_at,
    )
    db.add(task)
    db.flush()
    if task_status == TaskStatus.DONE.value:
        sync_habit_logs_on_task_done(db, task, reference_date=today)
    log_task_created(db, task, source="web")
    db.commit()
    schedule_daily_note_sync(background_tasks)

    return _load_task_out(db, task)


@router.post("/parse-preview", response_model=ParsePreviewOut)
def parse_preview(payload: QuickAddRequest, db: Session = Depends(get_db)) -> ParsePreviewOut:
    """Preview parsed tokens from quick-add input without saving."""
    parser = _build_parser(db, reference_date=payload.reference_date)
    try:
        parsed = parser.parse(
            payload.text,
            default_area_id=payload.default_area_id,
            default_project_id=payload.default_project_id,
            default_status=payload.default_status,
            default_due_date=payload.default_due_date,
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    raw_rule = getattr(parsed, "recurrence_rule", None)
    rule_out = (
        raw_rule
        if isinstance(raw_rule, RecurrenceRule)
        else (RecurrenceRule.model_validate(raw_rule) if raw_rule is not None else None)
    )

    return ParsePreviewOut(
        title=parsed.title,
        priority=parsed.priority,
        due_date=parsed.due_date,
        due_time=parsed.due_time,
        estimated_minutes=parsed.estimated_minutes,
        status=parsed.status,
        area_id=parsed.area_id,
        area_name=parsed.area_name,
        project_id=parsed.project_id,
        project_name=parsed.project_name,
        place_id=parsed.place_id,
        place_name=parsed.place_name,
        place_monogram=parsed.place_monogram,
        recurrence_rule=rule_out,
        warnings=parsed.warnings,
    )


@router.post("/quick-add", response_model=QuickAddResponse, status_code=status.HTTP_201_CREATED)
def quick_add_task(
    payload: QuickAddRequest,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
) -> QuickAddResponse:
    """Parse quick-add input and immediately create the task."""
    parser = _build_parser(db, reference_date=payload.reference_date)
    try:
        parsed = parser.parse(
            payload.text,
            default_area_id=payload.default_area_id,
            default_project_id=payload.default_project_id,
            default_status=payload.default_status,
            default_due_date=payload.default_due_date,
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    raw_rule = getattr(parsed, "recurrence_rule", None)
    parsed_rule = (
        raw_rule
        if isinstance(raw_rule, RecurrenceRule)
        else (RecurrenceRule.model_validate(raw_rule) if raw_rule is not None else None)
    )
    reference_date = payload.reference_date or _today_local()
    due_date, recurrence_rule_json = _prepare_recurrence(
        parsed_rule, parsed.due_date, reference_date
    )
    task_status = parsed.status
    if due_date is not None and task_status == TaskStatus.INBOX.value:
        task_status = TaskStatus.ACTIVE.value

    task = Task(
        title=parsed.title,
        status=task_status,
        priority=parsed.priority,
        due_date=due_date,
        due_time=parsed.due_time,
        estimated_minutes=parsed.estimated_minutes,
        area_id=parsed.area_id,
        project_id=parsed.project_id,
        place_id=parsed.place_id,
        recurrence_rule=recurrence_rule_json,
    )
    db.add(task)
    db.flush()
    if task_status == TaskStatus.DONE.value:
        sync_habit_logs_on_task_done(db, task, reference_date=reference_date)
    log_task_created(db, task, source="web")
    db.commit()
    schedule_daily_note_sync(background_tasks)

    return QuickAddResponse(task=_load_task_out(db, task), warnings=parsed.warnings)


@router.patch("/{task_id}", response_model=TaskOut)
def update_task(
    task_id: uuid.UUID,
    payload: TaskUpdate,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
) -> TaskOut:
    """Update a task, tracking postponements and syncing area/completion state."""
    task = db.get(Task, task_id)
    if task is None:
        raise HTTPException(status_code=404, detail="Task not found")

    fields_set = payload.model_fields_set
    old_status = task.status
    old_due_date = task.due_date
    old_postpone_count = task.postpone_count

    if ("location_lat" in fields_set) != ("location_lng" in fields_set):
        raise HTTPException(
            status_code=422, detail="location_lat and location_lng must be provided together"
        )

    if "title" in fields_set and payload.title is not None:
        task.title = payload.title
    if "description" in fields_set:
        task.description = payload.description
    if "priority" in fields_set and payload.priority is not None:
        task.priority = payload.priority
    if "due_time" in fields_set:
        task.due_time = payload.due_time
    if "estimated_minutes" in fields_set:
        task.estimated_minutes = payload.estimated_minutes
    if "goal_id" in fields_set:
        if payload.goal_id is not None and db.get(Goal, payload.goal_id) is None:
            raise HTTPException(status_code=404, detail="Goal not found")
        task.goal_id = payload.goal_id
    if "habit_id" in fields_set:
        if payload.habit_id is not None and db.get(Habit, payload.habit_id) is None:
            raise HTTPException(status_code=404, detail="Habit not found")
        task.habit_id = payload.habit_id

    if "due_date" in fields_set:
        old_due = task.due_date
        new_due = payload.due_date
        if old_due is not None and new_due is not None and new_due > old_due:
            task.postpone_count += 1
        task.due_date = new_due

    if "recurrence_rule" in fields_set:
        if payload.recurrence_rule is None:
            task.recurrence_rule = None
        else:
            normalized_rule = normalize_recurrence_rule(
                payload.recurrence_rule, task.due_date or _today_local()
            )
            task.recurrence_rule = normalized_rule.model_dump(mode="json")

    if "project_id" in fields_set:
        if payload.project_id is not None:
            project = db.get(Project, payload.project_id)
            if project is None:
                raise HTTPException(status_code=404, detail="Project not found")
            task.project_id = project.id
            task.area_id = project.area_id
        else:
            task.project_id = None
            if "area_id" in fields_set:
                task.area_id = payload.area_id
    elif "area_id" in fields_set:
        if payload.area_id is not None and db.get(Area, payload.area_id) is None:
            raise HTTPException(status_code=404, detail="Area not found")
        task.area_id = payload.area_id

    if "place_id" in fields_set:
        if payload.place_id is not None:
            place = db.get(Place, payload.place_id)
            if place is None:
                raise HTTPException(status_code=404, detail="Place not found")
            task.place_id = place.id
            if "location_name" not in fields_set:
                task.location_name = None
            if "location_address" not in fields_set:
                task.location_address = None
            if "location_lat" not in fields_set:
                task.location_lat = None
            if "location_lng" not in fields_set:
                task.location_lng = None
        else:
            task.place_id = None

    if "location_name" in fields_set:
        task.location_name = payload.location_name
    if "location_address" in fields_set:
        task.location_address = payload.location_address
    if "location_lat" in fields_set:
        task.location_lat = payload.location_lat
    if "location_lng" in fields_set:
        task.location_lng = payload.location_lng
    if "location_radius_meters" in fields_set:
        task.location_radius_meters = payload.location_radius_meters
    if "location_monogram" in fields_set:
        task.location_monogram = payload.location_monogram

    if (task.location_lat is None) != (task.location_lng is None):
        raise HTTPException(
            status_code=422, detail="location_lat and location_lng must be provided together"
        )

    if "status" in fields_set and payload.status is not None:
        prev_status = task.status
        task.status = payload.status
        if payload.status == TaskStatus.DONE.value and prev_status != TaskStatus.DONE.value:
            task.completed_at = datetime.now(UTC)
            sync_habit_logs_on_task_done(db, task, reference_date=_today_local())
            sync_goal_smart_actions_for_task(db, task)
        elif payload.status != TaskStatus.DONE.value and prev_status == TaskStatus.DONE.value:
            task.completed_at = None
            remove_habit_logs_on_task_reopen(db, task)
            sync_goal_smart_actions_for_task(db, task)

    if task.status == TaskStatus.DONE.value and old_status != TaskStatus.DONE.value:
        log_task_completed(db, task, source="web")
    elif task.status != TaskStatus.DONE.value and old_status == TaskStatus.DONE.value:
        log_task_reopened(db, task, source="web")
    elif task.postpone_count > old_postpone_count or (
        old_due_date is not None and task.due_date is not None and task.due_date > old_due_date
    ):
        log_task_postponed(db, task, old_due_date, task.due_date, source="web")
    elif task.due_date != old_due_date:
        log_task_rescheduled(db, task, old_due_date, task.due_date, source="web")
    elif task.status != old_status:
        log_task_status_changed(db, task, old_status, task.status, source="web")
    elif fields_set:
        log_task_updated(db, task, sorted(fields_set), source="web")

    db.commit()
    schedule_daily_note_sync(background_tasks)

    return _load_task_out(db, task)


@router.post("/{task_id}/complete", response_model=TaskOut)
def toggle_complete_task(
    task_id: uuid.UUID,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
) -> TaskOut:
    """Toggle task completion between done and active/inbox, spawning next recurrence if due."""
    task = db.get(Task, task_id)
    if task is None:
        raise HTTPException(status_code=404, detail="Task not found")

    obsolete_next_task_id: uuid.UUID | None = None
    if task.status == TaskStatus.DONE.value:
        obsolete_next_task_id = reopen_task(db, task)
        log_task_reopened(db, task, source="web")
    else:
        mark_task_done(db, task)
        log_task_completed(db, task, source="web")

    db.commit()
    schedule_daily_note_sync(background_tasks)

    return _load_task_out(db, task, obsolete_next_task_id=obsolete_next_task_id)


@router.delete("/{task_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_task(
    task_id: uuid.UUID,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
) -> None:
    """Delete a task."""
    task = db.get(Task, task_id)
    if task is None:
        raise HTTPException(status_code=404, detail="Task not found")
    log_task_deleted(db, task, source="web")
    clear_smart_action_links_for_task(db, task.id, user_id=task.user_id)
    db.delete(task)
    db.commit()
    schedule_daily_note_sync(background_tasks)
