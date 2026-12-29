import uuid
from datetime import UTC, date, datetime
from zoneinfo import ZoneInfo

from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from app.core.config import settings
from app.core.extensions import (
    get_task_extra_fields,
    get_task_query_options,
    run_recurring_task_clone_hooks,
)
from app.models.place import Place
from app.models.task import Task, TaskStatus
from app.schemas.location_base import ResolvedLocationOut
from app.schemas.place import PlaceSummaryOut, derive_monogram
from app.schemas.task import RecurrenceRule, TaskOut
from app.services.goal_sync import sync_goal_smart_actions_for_task
from app.services.habits import remove_habit_logs_on_task_reopen, sync_habit_logs_on_task_done
from app.services.recurrence import compute_next_occurrence

DEFAULT_LOCATION_COLOR = "#ec4899"


def to_place_summary(place: Place | None) -> PlaceSummaryOut | None:
    if place is None:
        return None
    return PlaceSummaryOut(
        id=place.id,
        name=place.name,
        slug=place.slug,
        address=place.address,
        latitude=place.latitude,
        longitude=place.longitude,
        radius_meters=place.radius_meters,
        monogram=place.monogram,
        color=place.color,
        area_id=place.area_id,
        area_name=place.area.name if place.area else None,
    )


def to_task_out(task: Task, obsolete_next_task_id: uuid.UUID | None = None) -> TaskOut:
    extra_fields = get_task_extra_fields(task)
    return TaskOut(
        id=task.id,
        title=task.title,
        description=task.description,
        status=task.status,
        priority=task.priority,
        due_date=task.due_date,
        due_time=task.due_time,
        estimated_minutes=task.estimated_minutes,
        area_id=task.area_id,
        area_name=task.area.name if task.area else None,
        project_id=task.project_id,
        project_name=task.project.name if task.project else None,
        goal_id=task.goal_id,
        goal_title=task.goal.title if task.goal else None,
        habit_id=task.habit_id,
        habit_title=task.habit.title if task.habit else None,
        habit_color=task.habit.color if task.habit else None,
        habit_icon=task.habit.icon if task.habit else None,
        place_id=task.place_id,
        location_name=task.location_name,
        location_address=task.location_address,
        location_lat=task.location_lat,
        location_lng=task.location_lng,
        location_radius_meters=task.location_radius_meters,
        location_monogram=task.location_monogram,
        place=to_place_summary(task.place),
        resolved_location=resolve_task_location(task),
        postpone_count=task.postpone_count,
        recurrence_rule=(
            RecurrenceRule.model_validate(task.recurrence_rule)
            if task.recurrence_rule is not None
            else None
        ),
        recurrence_parent_id=task.recurrence_parent_id,
        recurrence_occurrence_index=task.recurrence_occurrence_index,
        obsolete_next_task_id=obsolete_next_task_id,
        completed_at=task.completed_at,
        created_at=task.created_at,
        updated_at=task.updated_at,
        **extra_fields,
    )


def load_task_out(
    db: Session, task: Task, obsolete_next_task_id: uuid.UUID | None = None
) -> TaskOut:
    loaded = db.scalar(
        select(Task)
        .options(
            joinedload(Task.area),
            joinedload(Task.project),
            joinedload(Task.goal),
            joinedload(Task.habit),
            joinedload(Task.place).joinedload(Place.area),
            *get_task_query_options(),
        )
        .where(Task.id == task.id)
    )
    return to_task_out(loaded or task, obsolete_next_task_id=obsolete_next_task_id)


def today_local() -> date:
    """Return today's date in the configured application timezone."""
    return datetime.now(ZoneInfo(settings.app_timezone)).date()


def resolve_task_location(
    task: Task, *, default_radius_meters: int = 150
) -> ResolvedLocationOut | None:
    """Resolve effective location from linked Place and/or ad-hoc task location fields."""
    if task.place is not None:
        place = task.place
        color = (
            place.color
            or (place.area.color if place.area else None)
            or (task.area.color if task.area else None)
            or DEFAULT_LOCATION_COLOR
        )
        return ResolvedLocationOut(
            label=task.location_name or place.name,
            address=(
                task.location_address if task.location_address is not None else place.address
            ),
            latitude=task.location_lat if task.location_lat is not None else place.latitude,
            longitude=task.location_lng if task.location_lng is not None else place.longitude,
            radius_meters=(
                task.location_radius_meters
                if task.location_radius_meters is not None
                else place.radius_meters
            ),
            monogram=task.location_monogram or place.monogram,
            color=color,
            place_id=place.id,
            is_saved_place=True,
        )

    if task.location_lat is not None and task.location_lng is not None:
        label = task.location_name or task.location_address or task.title
        color = (task.area.color if task.area else None) or DEFAULT_LOCATION_COLOR
        return ResolvedLocationOut(
            label=label,
            address=task.location_address,
            latitude=task.location_lat,
            longitude=task.location_lng,
            radius_meters=(
                task.location_radius_meters
                if task.location_radius_meters is not None
                else default_radius_meters
            ),
            monogram=task.location_monogram or derive_monogram(label),
            color=color,
            place_id=None,
            is_saved_place=False,
        )

    return None


def mark_task_done(
    db: Session,
    task: Task,
    *,
    reference_date: date | None = None,
    sync_smart_actions: bool = True,
) -> Task | None:
    """Mark a task as done and spawn its next recurring occurrence if configured."""
    if task.status == TaskStatus.DONE.value:
        return None

    task.status = TaskStatus.DONE.value
    task.completed_at = datetime.now(UTC)

    sync_habit_logs_on_task_done(db, task, reference_date=reference_date or today_local())
    if sync_smart_actions:
        sync_goal_smart_actions_for_task(db, task)

    next_task: Task | None = None
    if task.recurrence_rule is not None:
        rule = RecurrenceRule.model_validate(task.recurrence_rule)
        next_due = compute_next_occurrence(
            rule, reference_date or today_local(), task.recurrence_occurrence_index
        )
        if next_due is not None:
            next_task = Task(
                title=task.title,
                description=task.description,
                priority=task.priority,
                due_time=task.due_time,
                estimated_minutes=task.estimated_minutes,
                area_id=task.area_id,
                project_id=task.project_id,
                goal_id=task.goal_id,
                habit_id=task.habit_id,
                place_id=task.place_id,
                location_name=task.location_name,
                location_address=task.location_address,
                location_lat=task.location_lat,
                location_lng=task.location_lng,
                location_radius_meters=task.location_radius_meters,
                location_monogram=task.location_monogram,
                recurrence_rule=task.recurrence_rule,
                status=TaskStatus.ACTIVE.value,
                due_date=next_due,
                recurrence_parent_id=task.id,
                recurrence_occurrence_index=task.recurrence_occurrence_index + 1,
                postpone_count=0,
            )
            db.add(next_task)
            run_recurring_task_clone_hooks(db, task, next_task)

    return next_task


def reopen_task(
    db: Session, task: Task, *, sync_smart_actions: bool = True
) -> uuid.UUID | None:
    """Reopen a done task back to active/inbox and return latest uncompleted child ID if any."""
    has_context = (
        task.area_id is not None
        or task.project_id is not None
        or task.due_date is not None
        or task.place_id is not None
        or (task.location_lat is not None and task.location_lng is not None)
    )
    task.status = TaskStatus.ACTIVE.value if has_context else TaskStatus.INBOX.value
    task.completed_at = None

    remove_habit_logs_on_task_reopen(db, task)
    if sync_smart_actions:
        sync_goal_smart_actions_for_task(db, task)

    active_child = db.scalar(
        select(Task)
        .where(
            Task.recurrence_parent_id == task.id,
            Task.status != TaskStatus.DONE.value,
        )
        .order_by(Task.created_at.desc())
    )
    return active_child.id if active_child is not None else None
