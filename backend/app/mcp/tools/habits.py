from __future__ import annotations

import uuid
from typing import Any, Literal

from mcp.server.mcpserver.exceptions import ToolError
from pydantic import ValidationError
from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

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
from app.models.habit import (
    Habit,
    HabitCadence,
    HabitDirection,
    HabitLog,
    HabitLogSource,
    HabitMetricType,
    HabitStatus,
)
from app.models.project import Project
from app.models.task import Task, TaskStatus
from app.schemas.habit import (
    HabitCreate,
    HabitDetailOut,
    HabitFreezeCreate,
    HabitLogCreate,
    HabitUpdate,
)
from app.schemas.task import RecurrenceRule
from app.services.activity_logger import (
    log_habit_frozen,
    log_habit_log_deleted,
    log_habit_logged,
    log_habit_unlogged,
    log_task_created,
    sync_today_daily_note_safe,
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
    upsert_habit_log,
)
from app.services.recurrence import compute_first_occurrence, normalize_recurrence_rule
from app.services.task_completion import load_task_out, to_task_out

_HABIT_CLEARABLE_FIELDS = {
    "description",
    "unit",
    "area_id",
    "goal_id",
    "linked_project_id",
    "health_metric_key",
}


def _load_habit_with_relations(db: Session, habit_id: uuid.UUID) -> Habit | None:
    return db.scalar(
        select(Habit)
        .options(
            joinedload(Habit.area),
            joinedload(Habit.goal),
            joinedload(Habit.linked_project),
        )
        .where(Habit.id == habit_id)
    )


def _validate_habit_fks(
    db: Session,
    *,
    area_uuid: uuid.UUID | None,
    goal_uuid: uuid.UUID | None,
    project_uuid: uuid.UUID | None,
) -> None:
    if area_uuid and db.get(Area, area_uuid) is None:
        raise ToolError(f"Area not found: {area_uuid}")
    if goal_uuid and db.get(Goal, goal_uuid) is None:
        raise ToolError(f"Goal not found: {goal_uuid}")
    if project_uuid and db.get(Project, project_uuid) is None:
        raise ToolError(f"Project not found: {project_uuid}")


@mcp_server.tool()
def list_habits(
    status: str = "active",
    area_id: str | None = None,
    goal_id: str | None = None,
    cadence_type: str | None = None,
    reference_date: str | None = None,
) -> list[dict[str, Any]]:
    """List habits with computed today/period progress, streaks, and freeze eligibility.
    status can be 'active', 'paused', 'archived', or 'all'.
    """
    with get_db_session() as db:
        stmt = select(Habit).options(
            joinedload(Habit.area),
            joinedload(Habit.goal),
            joinedload(Habit.linked_project),
        )
        if status != "all":
            try:
                status_val = HabitStatus(status).value
            except ValueError as exc:
                raise ToolError(f"Invalid habit status: {status}") from exc
            stmt = stmt.where(Habit.status == status_val)

        area_uuid = parse_uuid(area_id, "area_id")
        if area_uuid is not None:
            stmt = stmt.where(Habit.area_id == area_uuid)

        goal_uuid = parse_uuid(goal_id, "goal_id")
        if goal_uuid is not None:
            stmt = stmt.where(Habit.goal_id == goal_uuid)

        if cadence_type is not None:
            try:
                cadence_val = HabitCadence(cadence_type).value
            except ValueError as exc:
                raise ToolError(f"Invalid cadence_type: {cadence_type}") from exc
            stmt = stmt.where(Habit.cadence_type == cadence_val)

        habits = db.scalars(stmt.order_by(Habit.sort_order.asc(), Habit.created_at.asc())).all()
        ref = parse_date(reference_date, "reference_date") or today_for_user(db)
        habits_out = build_habits_out(db, habits, reference_date=ref)
        return [h.model_dump(mode="json") for h in habits_out]


@mcp_server.tool()
def get_habit(
    habit_id: str,
    reference_date: str | None = None,
) -> dict[str, Any]:
    """Read full details for a single habit, including linked GTD tasks and recent logs."""
    hid = require_uuid(habit_id, "habit_id")
    with get_db_session() as db:
        habit = _load_habit_with_relations(db, hid)
        if habit is None:
            raise ToolError(f"Habit not found: {habit_id}")
        ref = parse_date(reference_date, "reference_date") or today_for_user(db)
        base = build_habit_out(db, habit, reference_date=ref)

        linked_tasks = db.scalars(
            select(Task)
            .options(
                joinedload(Task.area),
                joinedload(Task.project),
                joinedload(Task.goal),
                joinedload(Task.habit),
            )
            .where(Task.habit_id == habit.id, Task.status != TaskStatus.ARCHIVED.value)
            .order_by(Task.due_date.asc().nulls_last(), Task.created_at.desc())
            .limit(30)
        ).all()

        recent_logs = db.scalars(
            select(HabitLog)
            .options(joinedload(HabitLog.task))
            .where(HabitLog.habit_id == habit.id)
            .order_by(HabitLog.log_date.desc(), HabitLog.created_at.desc())
            .limit(30)
        ).all()

        detail = HabitDetailOut(
            **base.model_dump(),
            linked_tasks=[to_task_out(t) for t in linked_tasks],
            recent_logs=[to_habit_log_out(log) for log in recent_logs],
        )
        return detail.model_dump(mode="json")


@mcp_server.tool()
def get_habit_history(
    habit_id: str,
    start_date: str | None = None,
    end_date: str | None = None,
) -> dict[str, Any]:
    """Read daily status cells and logged entries/freezes for a habit in [start_date, end_date].
    Defaults to the last 30 days ending today.
    """
    from datetime import timedelta

    hid = require_uuid(habit_id, "habit_id")
    with get_db_session() as db:
        habit = _load_habit_with_relations(db, hid)
        if habit is None:
            raise ToolError(f"Habit not found: {habit_id}")

        today = today_for_user(db)
        end = parse_date(end_date, "end_date") or today
        start = parse_date(start_date, "start_date") or (end - timedelta(days=29))
        if start > end:
            raise ToolError("start_date must be <= end_date")

        all_logs = db.scalars(
            select(HabitLog)
            .options(joinedload(HabitLog.task))
            .where(HabitLog.habit_id == habit.id)
            .order_by(HabitLog.log_date.asc(), HabitLog.created_at.asc())
        ).all()
        cells = build_history_cells(habit, all_logs, start, end, today)
        range_logs = [log for log in all_logs if start <= log.log_date <= end]

        return {
            "habit": build_habit_out(db, habit, reference_date=today).model_dump(mode="json"),
            "start_date": start.isoformat(),
            "end_date": end.isoformat(),
            "cells": [c.model_dump(mode="json") for c in cells],
            "logs": [to_habit_log_out(log).model_dump(mode="json") for log in range_logs],
        }


@mcp_server.tool()
def create_habit(
    title: str,
    description: str | None = None,
    cadence_type: str = "daily",
    target_weekdays: list[int] | None = None,
    metric_type: str = "boolean",
    direction: str = "at_least",
    target_value: float = 1.0,
    unit: str | None = None,
    area_id: str | None = None,
    goal_id: str | None = None,
    linked_project_id: str | None = None,
    freeze_allowance_per_month: int = 2,
    health_metric_key: str | None = None,
    icon: str = "flame",
    color: str = "#10b981",
    start_date: str | None = None,
    sort_order: int = 0,
) -> dict[str, Any]:
    """Create a new habit in Itera."""
    check_write_access()
    with get_db_session() as db:
        today = today_for_user(db)
        area_uuid = parse_uuid(area_id, "area_id")
        goal_uuid = parse_uuid(goal_id, "goal_id")
        project_uuid = parse_uuid(linked_project_id, "linked_project_id")
        _validate_habit_fks(db, area_uuid=area_uuid, goal_uuid=goal_uuid, project_uuid=project_uuid)

        parsed_start = parse_date(start_date, "start_date") or today
        try:
            payload = HabitCreate(
                title=title,
                description=description,
                icon=icon,
                color=color,
                cadence_type=HabitCadence(cadence_type),
                target_weekdays=target_weekdays,
                metric_type=HabitMetricType(metric_type),
                direction=HabitDirection(direction),
                target_value=target_value,
                unit=unit,
                freeze_allowance_per_month=freeze_allowance_per_month,
                start_date=parsed_start,
                area_id=area_uuid,
                goal_id=goal_uuid,
                linked_project_id=project_uuid,
                health_metric_key=health_metric_key,
                sort_order=sort_order,
            )
        except (ValidationError, ValueError) as exc:
            raise ToolError(str(exc)) from exc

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
            area_id=payload.area_id,
            goal_id=payload.goal_id,
            linked_project_id=payload.linked_project_id,
            health_metric_key=payload.health_metric_key,
            sort_order=payload.sort_order,
        )
        db.add(habit)
        db.commit()
        loaded = _load_habit_with_relations(db, habit.id) or habit
        return build_habit_out(db, loaded, reference_date=today).model_dump(mode="json")


@mcp_server.tool()
def update_habit(
    habit_id: str,
    title: str | None = None,
    description: str | None = None,
    icon: str | None = None,
    color: str | None = None,
    cadence_type: str | None = None,
    target_weekdays: list[int] | None = None,
    metric_type: str | None = None,
    direction: str | None = None,
    target_value: float | None = None,
    unit: str | None = None,
    status: str | None = None,
    freeze_allowance_per_month: int | None = None,
    start_date: str | None = None,
    area_id: str | None = None,
    goal_id: str | None = None,
    linked_project_id: str | None = None,
    health_metric_key: str | None = None,
    sort_order: int | None = None,
    clear_fields: list[str] | None = None,
) -> dict[str, Any]:
    """Partially update an existing habit (including status: active, paused, archived).
    Use clear_fields to clear optional fields (description, unit, area_id, goal_id,
    linked_project_id, health_metric_key).
    """
    check_write_access()
    hid = require_uuid(habit_id, "habit_id")
    to_clear = validate_clear_fields(clear_fields, _HABIT_CLEARABLE_FIELDS)
    with get_db_session() as db:
        habit = _load_habit_with_relations(db, hid)
        if habit is None:
            raise ToolError(f"Habit not found: {habit_id}")
        today = today_for_user(db)

        raw_fields: dict[str, Any] = {}
        if title is not None:
            raw_fields["title"] = title
        if description is not None:
            raw_fields["description"] = description
        if icon is not None:
            raw_fields["icon"] = icon
        if color is not None:
            raw_fields["color"] = color
        if cadence_type is not None:
            raw_fields["cadence_type"] = cadence_type
        if target_weekdays is not None:
            raw_fields["target_weekdays"] = target_weekdays
        if metric_type is not None:
            raw_fields["metric_type"] = metric_type
        if direction is not None:
            raw_fields["direction"] = direction
        if target_value is not None:
            raw_fields["target_value"] = target_value
        if unit is not None:
            raw_fields["unit"] = unit
        if status is not None:
            raw_fields["status"] = status
        if freeze_allowance_per_month is not None:
            raw_fields["freeze_allowance_per_month"] = freeze_allowance_per_month
        if start_date is not None:
            raw_fields["start_date"] = parse_date(start_date, "start_date")
        if area_id is not None:
            raw_fields["area_id"] = parse_uuid(area_id, "area_id")
        if goal_id is not None:
            raw_fields["goal_id"] = parse_uuid(goal_id, "goal_id")
        if linked_project_id is not None:
            raw_fields["linked_project_id"] = parse_uuid(linked_project_id, "linked_project_id")
        if health_metric_key is not None:
            raw_fields["health_metric_key"] = health_metric_key
        if sort_order is not None:
            raw_fields["sort_order"] = sort_order

        try:
            payload = HabitUpdate.model_validate(raw_fields)
        except ValidationError as exc:
            raise ToolError(str(exc)) from exc

        _validate_habit_fks(
            db,
            area_uuid=payload.area_id,
            goal_uuid=payload.goal_id,
            project_uuid=payload.linked_project_id,
        )

        fields_set = payload.model_fields_set
        for field_name in (
            "title",
            "description",
            "icon",
            "color",
            "unit",
            "freeze_allowance_per_month",
            "start_date",
            "area_id",
            "goal_id",
            "linked_project_id",
            "health_metric_key",
            "sort_order",
        ):
            if field_name in to_clear:
                setattr(habit, field_name, None)
            elif field_name in fields_set:
                setattr(habit, field_name, getattr(payload, field_name))

        if "cadence_type" in fields_set and payload.cadence_type is not None:
            habit.cadence_type = payload.cadence_type.value
            if payload.cadence_type != HabitCadence.WEEKDAYS:
                habit.target_weekdays = None
        if "target_weekdays" in fields_set:
            habit.target_weekdays = payload.target_weekdays
        if habit.cadence_type == HabitCadence.WEEKDAYS.value and not habit.target_weekdays:
            raise ToolError("target_weekdays must be non-empty when cadence_type is 'weekdays'")

        if "metric_type" in fields_set and payload.metric_type is not None:
            habit.metric_type = payload.metric_type.value
        if "direction" in fields_set and payload.direction is not None:
            habit.direction = payload.direction.value
        if "target_value" in fields_set and payload.target_value is not None:
            habit.target_value = payload.target_value
        if habit.direction == HabitDirection.AT_LEAST.value and habit.target_value <= 0:
            raise ToolError("target_value must be > 0 when direction is 'at_least'")

        if "status" in fields_set and payload.status is not None:
            apply_status_transition(habit, payload.status, today)

        db.commit()
        loaded = _load_habit_with_relations(db, habit.id) or habit
        return build_habit_out(db, loaded, reference_date=today).model_dump(mode="json")


@mcp_server.tool()
def log_habit(
    habit_id: str,
    value: float = 1.0,
    log_date: str | None = None,
    mode: Literal["set", "increment"] = "increment",
    note: str | None = None,
    external_id: str | None = None,
) -> dict[str, Any]:
    """Log a habit completion or quantitative value (recorded with source='mcp')."""
    check_write_access()
    hid = require_uuid(habit_id, "habit_id")
    with get_db_session() as db:
        habit = _load_habit_with_relations(db, hid)
        if habit is None:
            raise ToolError(f"Habit not found: {habit_id}")
        today = today_for_user(db)
        try:
            payload = HabitLogCreate(
                log_date=parse_date(log_date, "log_date"),
                value=value,
                mode=mode,
                source=HabitLogSource.MCP,
                external_id=external_id,
                note=note,
            )
        except ValidationError as exc:
            raise ToolError(str(exc)) from exc

        log = upsert_habit_log(db, habit, payload, today)
        if log is not None:
            log_habit_logged(db, habit, log, source="mcp")
        else:
            log_habit_unlogged(db, habit, log_date=payload.log_date or today, source="mcp")
        db.commit()
        if log is not None:
            db.refresh(log)
        loaded = _load_habit_with_relations(db, habit.id) or habit
        result = {
            "habit": build_habit_out(db, loaded, reference_date=today).model_dump(mode="json"),
            "log": to_habit_log_out(log).model_dump(mode="json") if log is not None else None,
        }
    sync_today_daily_note_safe()
    return result


@mcp_server.tool()
def freeze_habit_streak(
    habit_id: str,
    log_date: str | None = None,
    note: str | None = None,
) -> dict[str, Any]:
    """Apply a monthly streak freeze to a habit for a missed date (defaults to today)."""
    check_write_access()
    hid = require_uuid(habit_id, "habit_id")
    with get_db_session() as db:
        habit = _load_habit_with_relations(db, hid)
        if habit is None:
            raise ToolError(f"Habit not found: {habit_id}")
        today = today_for_user(db)
        try:
            freeze_log = apply_habit_freeze(
                db,
                habit,
                HabitFreezeCreate(log_date=parse_date(log_date, "log_date"), note=note),
                today,
            )
        except (HabitValidationError, HabitConflictError) as exc:
            raise ToolError(str(exc)) from exc

        log_habit_frozen(db, habit, freeze_date=freeze_log.log_date, source="mcp")
        db.commit()
        db.refresh(freeze_log)
        loaded = _load_habit_with_relations(db, habit.id) or habit
        result = {
            "habit": build_habit_out(db, loaded, reference_date=today).model_dump(mode="json"),
            "freeze_log": to_habit_log_out(freeze_log).model_dump(mode="json"),
        }
    sync_today_daily_note_safe()
    return result


@mcp_server.tool()
def delete_habit_log(
    habit_id: str,
    log_id: str,
) -> dict[str, Any]:
    """Delete a specific habit log entry by its ID (e.g. to remove an accidental manual log)."""
    check_write_access()
    hid = require_uuid(habit_id, "habit_id")
    lid = require_uuid(log_id, "log_id")
    with get_db_session() as db:
        habit = _load_habit_with_relations(db, hid)
        if habit is None:
            raise ToolError(f"Habit not found: {habit_id}")
        log = db.get(HabitLog, lid)
        if log is None or log.habit_id != hid:
            raise ToolError(f"Habit log not found: {log_id}")
        log_habit_log_deleted(db, habit, log_date=log.log_date, source="mcp")
        db.delete(log)
        db.commit()
        today = today_for_user(db)
        loaded = _load_habit_with_relations(db, habit.id) or habit
        result = {
            "deleted_log_id": str(lid),
            "habit": build_habit_out(db, loaded, reference_date=today).model_dump(mode="json"),
        }
    sync_today_daily_note_safe()
    return result


@mcp_server.tool()
def create_task_from_habit(
    habit_id: str,
    title: str | None = None,
    due_date: str | None = None,
    due_time: str | None = None,
    priority: int = 3,
    estimated_minutes: int | None = None,
) -> dict[str, Any]:
    """Create a recurring GTD task linked to a habit (matches the habit's cadence, area,
    goal, and linked project). Completing the task automatically logs the habit.
    """
    check_write_access()
    hid = require_uuid(habit_id, "habit_id")
    if priority < 1 or priority > 4:
        raise ToolError("priority must be between 1 and 4")
    if estimated_minutes is not None and estimated_minutes < 1:
        raise ToolError("estimated_minutes must be >= 1")

    with get_db_session() as db:
        habit = _load_habit_with_relations(db, hid)
        if habit is None:
            raise ToolError(f"Habit not found: {habit_id}")
        today = today_for_user(db)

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

        parsed_due = (
            parse_date(due_date, "due_date") or compute_first_occurrence(raw_rule, today) or today
        )
        normalized_rule = normalize_recurrence_rule(raw_rule, parsed_due)
        task_title = title.strip()[:500] if title and title.strip() else habit.title

        task = Task(
            title=task_title,
            status=TaskStatus.ACTIVE.value,
            priority=priority,
            due_date=parsed_due,
            due_time=parse_time(due_time, "due_time"),
            estimated_minutes=estimated_minutes,
            area_id=habit.area_id,
            project_id=habit.linked_project_id,
            goal_id=habit.goal_id,
            habit_id=habit.id,
            recurrence_rule=normalized_rule.model_dump(mode="json"),
        )
        db.add(task)
        db.flush()
        log_task_created(db, task, source="mcp")
        db.commit()
        result = load_task_out(db, task).model_dump(mode="json")
    sync_today_daily_note_safe()
    return result


@mcp_server.tool()
def delete_habit(habit_id: str, confirm: bool = False) -> dict[str, Any]:
    """Permanently delete a habit and its logs. Requires confirm=True.
    Prefer update_habit(habit_id=..., status='archived') for a safe reversible archive.
    """
    check_write_access()
    require_confirm(
        confirm,
        f"delete habit {habit_id}",
        safe_alternative="update_habit(status='archived')",
    )
    hid = require_uuid(habit_id, "habit_id")
    with get_db_session() as db:
        habit = db.get(Habit, hid)
        if habit is None:
            raise ToolError(f"Habit not found: {habit_id}")
        title = habit.title
        db.delete(habit)
        db.commit()
        return {"deleted": True, "habit_id": str(hid), "title": title}
