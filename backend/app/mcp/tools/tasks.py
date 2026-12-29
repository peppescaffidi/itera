from __future__ import annotations

import math
from datetime import timedelta
from typing import Any, Literal

from mcp.server.mcpserver.exceptions import ToolError
from pydantic import ValidationError
from sqlalchemy import and_, func, or_, select
from sqlalchemy.orm import joinedload

from app.api.v1.tasks import _build_parser
from app.core.extensions import get_task_query_options
from app.mcp.helpers import (
    check_write_access,
    get_db_session,
    parse_date,
    parse_time,
    parse_uuid,
    require_confirm,
    require_uuid,
    today_for_user,
    validate_clear_fields,
)
from app.mcp.instance import mcp_server
from app.models.area import Area
from app.models.goal import Goal
from app.models.habit import Habit
from app.models.location import LocationVisit
from app.models.place import Place
from app.models.project import Project
from app.models.task import Task, TaskStatus
from app.schemas.task import RecurrenceRule
from app.services.activity_logger import (
    log_task_completed,
    log_task_created,
    log_task_postponed,
    log_task_reopened,
    log_task_rescheduled,
    log_task_status_changed,
    log_task_updated,
    sync_today_daily_note_safe,
)
from app.services.goal_sync import (
    clear_smart_action_links_for_task,
    sync_goal_smart_actions_for_task,
)
from app.services.habits import remove_habit_logs_on_task_reopen
from app.services.recurrence import compute_first_occurrence, normalize_recurrence_rule
from app.services.task_completion import load_task_out, mark_task_done, to_task_out

_OPEN_STATUSES = [TaskStatus.INBOX.value, TaskStatus.ACTIVE.value]
_CLOSED_STATUSES = [TaskStatus.DONE.value, TaskStatus.ARCHIVED.value]

_TASK_CLEARABLE_FIELDS = {
    "description",
    "due_date",
    "due_time",
    "estimated_minutes",
    "area_id",
    "project_id",
    "goal_id",
    "habit_id",
    "recurrence_rule",
    "place_id",
    "location",
}


def _validate_inline_coords(lat: float | None, lng: float | None) -> None:
    if (lat is None) != (lng is None):
        raise ToolError("location_lat and location_lng must be provided together")
    if lat is not None and (not math.isfinite(lat) or not (-90.0 <= lat <= 90.0)):
        raise ToolError("location_lat must be a finite number between -90 and 90")
    if lng is not None and (not math.isfinite(lng) or not (-180.0 <= lng <= 180.0)):
        raise ToolError("location_lng must be a finite number between -180 and 180")


def _parse_recurrence_rule(raw: dict[str, Any] | None) -> RecurrenceRule | None:
    if raw is None:
        return None
    try:
        return RecurrenceRule.model_validate(raw)
    except ValidationError as exc:
        raise ToolError(f"Invalid recurrence_rule: {exc}") from exc


@mcp_server.tool()
def get_task_counts() -> dict[str, int]:
    """Return task counts for all GTD views (inbox, today, overdue, upcoming, waiting_for,
    someday_maybe, geolocated_open, pending_visits).
    """
    with get_db_session() as db:
        today = today_for_user(db)
        upcoming_end = today + timedelta(days=7)

        inbox = (
            db.scalar(select(func.count(Task.id)).where(Task.status == TaskStatus.INBOX.value)) or 0
        )
        today_count = (
            db.scalar(
                select(func.count(Task.id)).where(
                    Task.status.in_(_OPEN_STATUSES),
                    Task.due_date.is_not(None),
                    Task.due_date <= today,
                )
            )
            or 0
        )
        overdue = (
            db.scalar(
                select(func.count(Task.id)).where(
                    Task.status.in_(_OPEN_STATUSES),
                    Task.due_date.is_not(None),
                    Task.due_date < today,
                )
            )
            or 0
        )
        upcoming = (
            db.scalar(
                select(func.count(Task.id)).where(
                    Task.status.in_(_OPEN_STATUSES),
                    Task.due_date.is_not(None),
                    Task.due_date >= today,
                    Task.due_date <= upcoming_end,
                )
            )
            or 0
        )
        waiting_for = (
            db.scalar(
                select(func.count(Task.id)).where(Task.status == TaskStatus.WAITING_FOR.value)
            )
            or 0
        )
        someday_maybe = (
            db.scalar(
                select(func.count(Task.id)).where(Task.status == TaskStatus.SOMEDAY_MAYBE.value)
            )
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
        return {
            "inbox": inbox,
            "today": today_count,
            "overdue": overdue,
            "upcoming": upcoming,
            "waiting_for": waiting_for,
            "someday_maybe": someday_maybe,
            "geolocated_open": geolocated_open,
            "pending_visits": pending_visits,
        }


@mcp_server.tool()
def list_tasks(
    view: Literal[
        "inbox",
        "today",
        "overdue",
        "upcoming",
        "waiting_for",
        "someday_maybe",
        "unscheduled",
        "completed",
        "all",
    ] = "today",
    area_id: str | None = None,
    project_id: str | None = None,
    goal_id: str | None = None,
    habit_id: str | None = None,
    place_id: str | None = None,
    has_location: bool | None = None,
    priority: int | None = None,
    status: Literal["inbox", "active", "waiting_for", "someday_maybe", "done", "archived"]
    | None = None,
    start_date: str | None = None,
    end_date: str | None = None,
    q: str | None = None,
    limit: int = 30,
) -> list[dict[str, Any]]:
    """List Itera GTD tasks filtered by view, area, project, goal, habit, place, location,
    priority (1..4), status, date range (for upcoming), or search query.
    """
    with get_db_session() as db:
        today = today_for_user(db)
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
                Task.status.in_(_OPEN_STATUSES),
                Task.due_date.is_not(None),
                Task.due_date <= today,
            )
        elif view == "overdue":
            stmt = stmt.where(
                Task.status.in_(_OPEN_STATUSES),
                Task.due_date.is_not(None),
                Task.due_date < today,
            )
        elif view == "upcoming":
            range_start = parse_date(start_date, "start_date") or today
            range_end = parse_date(end_date, "end_date") or (range_start + timedelta(days=7))
            stmt = stmt.where(
                Task.status.in_(_OPEN_STATUSES),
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
        elif view == "all" and status is None:
            stmt = stmt.where(Task.status != TaskStatus.ARCHIVED.value)

        area_uuid = parse_uuid(area_id, "area_id")
        if area_uuid is not None:
            stmt = stmt.where(Task.area_id == area_uuid)
        project_uuid = parse_uuid(project_id, "project_id")
        if project_uuid is not None:
            stmt = stmt.where(Task.project_id == project_uuid)
        goal_uuid = parse_uuid(goal_id, "goal_id")
        if goal_uuid is not None:
            stmt = stmt.where(Task.goal_id == goal_uuid)
        habit_uuid = parse_uuid(habit_id, "habit_id")
        if habit_uuid is not None:
            stmt = stmt.where(Task.habit_id == habit_uuid)
        place_uuid = parse_uuid(place_id, "place_id")
        if place_uuid is not None:
            stmt = stmt.where(Task.place_id == place_uuid)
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
            if priority < 1 or priority > 4:
                raise ToolError("priority must be between 1 and 4")
            stmt = stmt.where(Task.priority == priority)
        if status is not None:
            stmt = stmt.where(Task.status == status)
        if q and q.strip():
            pattern = f"%{q.strip()}%"
            stmt = stmt.where(Task.title.ilike(pattern) | Task.description.ilike(pattern))

        clamped_limit = max(1, min(limit, 100))
        if view == "completed":
            stmt = stmt.order_by(Task.completed_at.desc().nulls_last()).limit(clamped_limit)
        else:
            stmt = stmt.order_by(
                Task.priority.asc(), Task.due_date.asc().nulls_last(), Task.created_at.desc()
            ).limit(clamped_limit)

        tasks = db.scalars(stmt).all()
        return [to_task_out(t).model_dump(mode="json") for t in tasks]


@mcp_server.tool()
def create_task(
    title: str,
    description: str | None = None,
    status: Literal["inbox", "active", "waiting_for", "someday_maybe"] = "inbox",
    priority: int = 4,
    due_date: str | None = None,
    due_time: str | None = None,
    estimated_minutes: int | None = None,
    area_id: str | None = None,
    project_id: str | None = None,
    goal_id: str | None = None,
    habit_id: str | None = None,
    recurrence_rule: dict[str, Any] | None = None,
    place_id: str | None = None,
    location_name: str | None = None,
    location_address: str | None = None,
    location_lat: float | None = None,
    location_lng: float | None = None,
    location_radius_meters: int | None = None,
    location_monogram: str | None = None,
) -> dict[str, Any]:
    """Create a new GTD task in Itera. Use YYYY-MM-DD for due_date and HH:MM for due_time.
    Priority is 1 (highest) to 4 (lowest). Optionally link area/project/goal/habit/place,
    attach a recurrence_rule, or set ad-hoc GPS coordinates.
    """
    check_write_access()
    clean_title = title.strip()
    if not clean_title:
        raise ToolError("Task title cannot be empty")
    if priority < 1 or priority > 4:
        raise ToolError("priority must be between 1 and 4")
    if estimated_minutes is not None and estimated_minutes < 1:
        raise ToolError("estimated_minutes must be >= 1")
    if location_radius_meters is not None and not (30 <= location_radius_meters <= 2000):
        raise ToolError("location_radius_meters must be between 30 and 2000")
    _validate_inline_coords(location_lat, location_lng)
    parsed_rule = _parse_recurrence_rule(recurrence_rule)

    with get_db_session() as db:
        area_uuid = parse_uuid(area_id, "area_id")
        project_uuid = parse_uuid(project_id, "project_id")
        goal_uuid = parse_uuid(goal_id, "goal_id")
        habit_uuid = parse_uuid(habit_id, "habit_id")
        place_uuid = parse_uuid(place_id, "place_id")

        if area_uuid and db.get(Area, area_uuid) is None:
            raise ToolError(f"Area not found: {area_id}")
        if project_uuid:
            proj = db.get(Project, project_uuid)
            if proj is None:
                raise ToolError(f"Project not found: {project_id}")
            if area_uuid is None:
                area_uuid = proj.area_id
        if goal_uuid and db.get(Goal, goal_uuid) is None:
            raise ToolError(f"Goal not found: {goal_id}")
        if habit_uuid and db.get(Habit, habit_uuid) is None:
            raise ToolError(f"Habit not found: {habit_id}")
        if place_uuid and db.get(Place, place_uuid) is None:
            raise ToolError(f"Place not found: {place_id}")

        parsed_due_date = parse_date(due_date, "due_date")
        parsed_due_time = parse_time(due_time, "due_time")

        recurrence_dict: dict[str, Any] | None = None
        if parsed_rule is not None:
            today = today_for_user(db)
            if parsed_due_date is None:
                parsed_due_date = compute_first_occurrence(parsed_rule, today) or today
            normalized_rule = normalize_recurrence_rule(parsed_rule, parsed_due_date)
            recurrence_dict = normalized_rule.model_dump(mode="json")

        effective_status = status
        if parsed_due_date is not None and effective_status == "inbox":
            effective_status = "active"

        task = Task(
            title=clean_title[:500],
            description=description.strip() if description and description.strip() else None,
            status=effective_status,
            priority=priority,
            due_date=parsed_due_date,
            due_time=parsed_due_time,
            estimated_minutes=estimated_minutes,
            area_id=area_uuid,
            project_id=project_uuid,
            goal_id=goal_uuid,
            habit_id=habit_uuid,
            recurrence_rule=recurrence_dict,
            place_id=place_uuid,
            location_name=location_name.strip()[:200]
            if location_name and location_name.strip()
            else None,
            location_address=(
                location_address.strip()[:500]
                if location_address and location_address.strip()
                else None
            ),
            location_lat=location_lat,
            location_lng=location_lng,
            location_radius_meters=location_radius_meters,
            location_monogram=(
                location_monogram.strip()[:2]
                if location_monogram and location_monogram.strip()
                else None
            ),
        )
        db.add(task)
        db.flush()
        log_task_created(db, task, source="mcp")
        db.commit()
        result = load_task_out(db, task).model_dump(mode="json")
    sync_today_daily_note_safe()
    return result


@mcp_server.tool()
def quick_add_task(
    text: str,
    preview_only: bool = False,
    reference_date: str | None = None,
) -> dict[str, Any]:
    """Create (or preview when preview_only=True) a task using Itera's natural-language quick
    parser (dates like 'domani 15:00', priorities p1..p4, duration '~30m', '@luogo', and
    '#Area' / '#Project' tags).
    """
    if not preview_only:
        check_write_access()
    cleaned = text.strip()
    if not cleaned:
        raise ToolError("text cannot be empty")
    ref_date = parse_date(reference_date, "reference_date")
    with get_db_session() as db:
        parser = _build_parser(db, reference_date=ref_date)
        parsed = parser.parse(cleaned)
        if preview_only:
            return {
                "preview": True,
                "title": parsed.title,
                "priority": parsed.priority,
                "due_date": parsed.due_date.isoformat() if parsed.due_date else None,
                "due_time": parsed.due_time.isoformat() if parsed.due_time else None,
                "estimated_minutes": parsed.estimated_minutes,
                "status": parsed.status,
                "area_id": str(parsed.area_id) if parsed.area_id else None,
                "area_name": parsed.area_name,
                "project_id": str(parsed.project_id) if parsed.project_id else None,
                "project_name": parsed.project_name,
                "place_id": str(parsed.place_id) if parsed.place_id else None,
                "place_name": parsed.place_name,
                "place_monogram": parsed.place_monogram,
                "recurrence_rule": parsed.recurrence_rule.model_dump(mode="json")
                if parsed.recurrence_rule
                else None,
                "warnings": parsed.warnings,
            }

        task = Task(
            title=parsed.title,
            status=parsed.status,
            priority=parsed.priority,
            due_date=parsed.due_date,
            due_time=parsed.due_time,
            estimated_minutes=parsed.estimated_minutes,
            area_id=parsed.area_id,
            project_id=parsed.project_id,
            place_id=parsed.place_id,
            recurrence_rule=parsed.recurrence_rule.model_dump(mode="json")
            if parsed.recurrence_rule
            else None,
        )
        db.add(task)
        db.flush()
        log_task_created(db, task, source="mcp")
        db.commit()
        result = {
            "task": load_task_out(db, task).model_dump(mode="json"),
            "warnings": parsed.warnings,
        }
    sync_today_daily_note_safe()
    return result


@mcp_server.tool()
def update_task(
    task_id: str,
    title: str | None = None,
    description: str | None = None,
    status: Literal["inbox", "active", "waiting_for", "someday_maybe", "done", "archived"]
    | None = None,
    priority: int | None = None,
    due_date: str | None = None,
    due_time: str | None = None,
    estimated_minutes: int | None = None,
    area_id: str | None = None,
    project_id: str | None = None,
    goal_id: str | None = None,
    habit_id: str | None = None,
    recurrence_rule: dict[str, Any] | None = None,
    place_id: str | None = None,
    location_name: str | None = None,
    location_address: str | None = None,
    location_lat: float | None = None,
    location_lng: float | None = None,
    location_radius_meters: int | None = None,
    location_monogram: str | None = None,
    clear_fields: list[str] | None = None,
) -> dict[str, Any]:
    """Partially update an existing task (reschedule, reprioritize, edit notes, move status,
    link habit/place/recurrence). Setting status='done' or reopening from 'done' syncs linked
    habit logs. Use clear_fields=[...] to clear optional fields (description, due_date, due_time,
    estimated_minutes, area_id, project_id, goal_id, habit_id, recurrence_rule, place_id, location).
    """
    check_write_access()
    tid = require_uuid(task_id, "task_id")
    to_clear = validate_clear_fields(clear_fields, _TASK_CLEARABLE_FIELDS)
    if estimated_minutes is not None and estimated_minutes < 1:
        raise ToolError("estimated_minutes must be >= 1")
    if location_radius_meters is not None and not (30 <= location_radius_meters <= 2000):
        raise ToolError("location_radius_meters must be between 30 and 2000")
    _validate_inline_coords(location_lat, location_lng)
    parsed_rule = _parse_recurrence_rule(recurrence_rule)

    with get_db_session() as db:
        task = db.get(Task, tid)
        if task is None:
            raise ToolError(f"Task not found: {task_id}")
        prev_status = task.status
        old_due_date = task.due_date
        old_postpone_count = task.postpone_count
        changed_fields: list[str] = []

        if title is not None:
            clean_title = title.strip()
            if not clean_title:
                raise ToolError("Task title cannot be empty")
            task.title = clean_title[:500]
            changed_fields.append("title")

        if "description" in to_clear:
            task.description = None
            changed_fields.append("description")
        elif description is not None:
            task.description = description.strip() or None
            changed_fields.append("description")

        if priority is not None:
            if priority < 1 or priority > 4:
                raise ToolError("priority must be between 1 and 4")
            task.priority = priority
            changed_fields.append("priority")

        if "due_date" in to_clear:
            task.due_date = None
            changed_fields.append("due_date")
        elif due_date is not None:
            new_date = parse_date(due_date, "due_date")
            if task.due_date and new_date and new_date > task.due_date:
                task.postpone_count += 1
            task.due_date = new_date
            changed_fields.append("due_date")

        if "due_time" in to_clear:
            task.due_time = None
            changed_fields.append("due_time")
        elif due_time is not None:
            task.due_time = parse_time(due_time, "due_time")
            changed_fields.append("due_time")

        if "estimated_minutes" in to_clear:
            task.estimated_minutes = None
            changed_fields.append("estimated_minutes")
        elif estimated_minutes is not None:
            task.estimated_minutes = estimated_minutes
            changed_fields.append("estimated_minutes")

        if "area_id" in to_clear:
            task.area_id = None
            changed_fields.append("area_id")
        elif area_id is not None:
            area_uuid = parse_uuid(area_id, "area_id")
            if area_uuid and db.get(Area, area_uuid) is None:
                raise ToolError(f"Area not found: {area_id}")
            task.area_id = area_uuid
            changed_fields.append("area_id")

        if "project_id" in to_clear:
            task.project_id = None
            changed_fields.append("project_id")
        elif project_id is not None:
            proj_uuid = parse_uuid(project_id, "project_id")
            if proj_uuid and db.get(Project, proj_uuid) is None:
                raise ToolError(f"Project not found: {project_id}")
            task.project_id = proj_uuid
            changed_fields.append("project_id")

        if "goal_id" in to_clear:
            task.goal_id = None
            changed_fields.append("goal_id")
        elif goal_id is not None:
            goal_uuid = parse_uuid(goal_id, "goal_id")
            if goal_uuid and db.get(Goal, goal_uuid) is None:
                raise ToolError(f"Goal not found: {goal_id}")
            task.goal_id = goal_uuid
            changed_fields.append("goal_id")

        if "habit_id" in to_clear:
            task.habit_id = None
            changed_fields.append("habit_id")
        elif habit_id is not None:
            habit_uuid = parse_uuid(habit_id, "habit_id")
            if habit_uuid and db.get(Habit, habit_uuid) is None:
                raise ToolError(f"Habit not found: {habit_id}")
            task.habit_id = habit_uuid
            changed_fields.append("habit_id")

        if "recurrence_rule" in to_clear:
            task.recurrence_rule = None
            changed_fields.append("recurrence_rule")
        elif parsed_rule is not None:
            anchor = (
                task.due_date
                or compute_first_occurrence(parsed_rule, today_for_user(db))
                or today_for_user(db)
            )
            if task.due_date is None:
                task.due_date = anchor
            task.recurrence_rule = normalize_recurrence_rule(parsed_rule, anchor).model_dump(
                mode="json"
            )
            changed_fields.append("recurrence_rule")

        if "place_id" in to_clear:
            task.place_id = None
            changed_fields.append("place_id")
        elif place_id is not None:
            place_uuid = parse_uuid(place_id, "place_id")
            if place_uuid and db.get(Place, place_uuid) is None:
                raise ToolError(f"Place not found: {place_id}")
            task.place_id = place_uuid
            changed_fields.append("place_id")

        if "location" in to_clear:
            task.location_name = None
            task.location_address = None
            task.location_lat = None
            task.location_lng = None
            task.location_radius_meters = None
            task.location_monogram = None
            changed_fields.append("location")
        else:
            if location_name is not None:
                task.location_name = location_name.strip()[:200] or None
                changed_fields.append("location_name")
            if location_address is not None:
                task.location_address = location_address.strip()[:500] or None
                changed_fields.append("location_address")
            if location_lat is not None and location_lng is not None:
                task.location_lat = location_lat
                task.location_lng = location_lng
                changed_fields.append("location_coords")
            if location_radius_meters is not None:
                task.location_radius_meters = location_radius_meters
                changed_fields.append("location_radius_meters")
            if location_monogram is not None:
                task.location_monogram = location_monogram.strip()[:2] or None
                changed_fields.append("location_monogram")

        if status is not None:
            if status == TaskStatus.DONE.value and prev_status != TaskStatus.DONE.value:
                mark_task_done(db, task)
            elif status != TaskStatus.DONE.value and prev_status == TaskStatus.DONE.value:
                task.status = status
                task.completed_at = None
                remove_habit_logs_on_task_reopen(db, task)
                sync_goal_smart_actions_for_task(db, task)
            else:
                task.status = status

        if task.status == TaskStatus.DONE.value and prev_status != TaskStatus.DONE.value:
            log_task_completed(db, task, source="mcp")
        elif task.status != TaskStatus.DONE.value and prev_status == TaskStatus.DONE.value:
            log_task_reopened(db, task, source="mcp")
        elif task.postpone_count > old_postpone_count or (
            old_due_date is not None and task.due_date is not None and task.due_date > old_due_date
        ):
            log_task_postponed(db, task, old_due_date, task.due_date, source="mcp")
        elif task.due_date != old_due_date:
            log_task_rescheduled(db, task, old_due_date, task.due_date, source="mcp")
        elif task.status != prev_status:
            log_task_status_changed(db, task, prev_status, task.status, source="mcp")
        elif changed_fields:
            log_task_updated(db, task, changed_fields, source="mcp")

        db.commit()
        result = load_task_out(db, task).model_dump(mode="json")
    sync_today_daily_note_safe()
    return result


@mcp_server.tool()
def complete_task(task_id: str) -> dict[str, Any]:
    """Mark a task as done (automatically schedules the next occurrence if recurring)."""
    check_write_access()
    tid = require_uuid(task_id, "task_id")
    with get_db_session() as db:
        task = db.get(Task, tid)
        if task is None:
            raise ToolError(f"Task not found: {task_id}")
        next_task = mark_task_done(db, task)
        log_task_completed(db, task, source="mcp")
        db.commit()
        result = {
            "completed_task": load_task_out(db, task).model_dump(mode="json"),
            "next_occurrence": load_task_out(db, next_task).model_dump(mode="json")
            if next_task
            else None,
        }
    sync_today_daily_note_safe()
    return result


@mcp_server.tool()
def archive_task(task_id: str) -> dict[str, Any]:
    """Safely archive a task (non-destructive alternative to deleting)."""
    check_write_access()
    tid = require_uuid(task_id, "task_id")
    with get_db_session() as db:
        task = db.get(Task, tid)
        if task is None:
            raise ToolError(f"Task not found: {task_id}")
        prev_status = task.status
        task.status = TaskStatus.ARCHIVED.value
        if prev_status != TaskStatus.ARCHIVED.value:
            log_task_status_changed(db, task, prev_status, task.status, source="mcp")
        db.commit()
        result = load_task_out(db, task).model_dump(mode="json")
    sync_today_daily_note_safe()
    return result


@mcp_server.tool()
def delete_task(task_id: str, confirm: bool = False) -> dict[str, Any]:
    """Permanently delete a task. Requires confirm=True.
    Prefer archive_task(task_id=...) for a safe non-destructive alternative.
    """
    check_write_access()
    require_confirm(
        confirm,
        f"delete task {task_id}",
        safe_alternative="archive_task",
    )
    tid = require_uuid(task_id, "task_id")
    with get_db_session() as db:
        task = db.get(Task, tid)
        if task is None:
            raise ToolError(f"Task not found: {task_id}")
        title = task.title
        clear_smart_action_links_for_task(db, task.id, user_id=task.user_id)
        db.delete(task)
        db.commit()
    sync_today_daily_note_safe()
    return {"deleted": True, "task_id": str(tid), "title": title}
