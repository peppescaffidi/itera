from __future__ import annotations

import uuid
from datetime import UTC, datetime, time
from typing import Any
from zoneinfo import ZoneInfo

from mcp.server.mcpserver.exceptions import ToolError
from sqlalchemy import func, select
from sqlalchemy.orm import joinedload

from app.api.v1.projects import _get_project_task_counts, _to_project_out
from app.mcp.helpers import (
    check_write_access,
    get_db_session,
    get_work_prefs,
    parse_uuid,
    require_confirm,
    require_uuid,
    validate_clear_fields,
)
from app.mcp.instance import mcp_server
from app.models.annual_plan import AnnualPlan
from app.models.area import Area
from app.models.calendar import CalendarConnection, CalendarEventCache
from app.models.goal import Goal
from app.models.habit import Habit, HabitCadence, HabitStatus
from app.models.leisure import LeisureItem, LeisureStatus
from app.models.project import Project
from app.models.task import Task, TaskStatus
from app.services.calendar import compute_free_slots
from app.services.habits import build_habits_out
from app.services.task_completion import to_task_out


@mcp_server.tool()
def get_overview() -> dict[str, Any]:
    """Return a concise snapshot of today's Itera state: overdue/today/inbox tasks, active habits,
    active goals, today's Google Calendar events & free slots, and leisure counts (including
    pending suggestions).
    """
    with get_db_session() as db:
        tz_name, work_start, work_end = get_work_prefs(db)
        tz = ZoneInfo(tz_name)
        now_local = datetime.now(tz)
        today = now_local.date()

        open_tasks = db.scalars(
            select(Task)
            .options(joinedload(Task.area), joinedload(Task.project), joinedload(Task.goal))
            .where(Task.status.in_([TaskStatus.INBOX.value, TaskStatus.ACTIVE.value]))
            .order_by(Task.priority.asc(), Task.due_date.asc().nulls_last())
            .limit(80)
        ).all()

        overdue = [t for t in open_tasks if t.due_date and t.due_date < today]
        due_today = [t for t in open_tasks if t.due_date == today]
        inbox = [t for t in open_tasks if t.status == TaskStatus.INBOX.value and not t.due_date]

        goals = db.scalars(
            select(Goal)
            .join(AnnualPlan)
            .options(joinedload(Goal.quarter), joinedload(Goal.area))
            .where(AnnualPlan.year == today.year, Goal.status == "active")
            .order_by(Goal.priority_order.asc())
            .limit(12)
        ).all()

        conn = db.scalar(select(CalendarConnection).where(CalendarConnection.provider == "google"))
        cal_events: list[dict[str, Any]] = []
        free_slots: list[dict[str, Any]] = []
        if conn is not None:
            day_start = datetime.combine(today, time.min, tzinfo=tz).astimezone(UTC)
            day_end = datetime.combine(today, time.max, tzinfo=tz).astimezone(UTC)
            events = db.scalars(
                select(CalendarEventCache)
                .where(
                    CalendarEventCache.connection_id == conn.id,
                    CalendarEventCache.end_at > day_start,
                    CalendarEventCache.start_at < day_end,
                )
                .order_by(CalendarEventCache.start_at.asc())
            ).all()
            cal_events = [
                {
                    "title": ev.title,
                    "start_at": ev.start_at.isoformat(),
                    "end_at": ev.end_at.isoformat(),
                    "is_all_day": ev.is_all_day,
                    "location": ev.location,
                }
                for ev in events
            ]
            free_slots = [
                {
                    "start_at": s.start_at.isoformat(),
                    "end_at": s.end_at.isoformat(),
                    "duration_minutes": s.duration_minutes,
                }
                for s in compute_free_slots(
                    events,
                    today,
                    today,
                    tz_name=tz_name,
                    work_start_hour=work_start,
                    work_end_hour=work_end,
                )
            ]

        leisure_rows = db.execute(
            select(LeisureItem.status, func.count(LeisureItem.id)).group_by(LeisureItem.status)
        ).all()
        leisure_map = dict(leisure_rows)

        active_habits = db.scalars(
            select(Habit)
            .options(
                joinedload(Habit.area),
                joinedload(Habit.goal),
                joinedload(Habit.linked_project),
            )
            .where(Habit.status == HabitStatus.ACTIVE.value)
            .order_by(Habit.sort_order.asc(), Habit.created_at.asc())
        ).all()
        habits_out = build_habits_out(db, active_habits, reference_date=today)
        due_today_habits = [
            h for h in habits_out if h.today_status not in {"rest", "paused", "future"}
        ]
        completed_today_habits = [
            h
            for h in habits_out
            if (
                h.current_period_status == "completed"
                if h.cadence_type == HabitCadence.WEEKLY
                else h.today_status == "completed"
            )
        ]
        at_risk_habits = [
            h
            for h in habits_out
            if (
                h.current_streak > 0
                and h.current_period_status in {"pending", "partial", "in_progress"}
            )
            or h.can_freeze_previous_period
        ]

        return {
            "now": now_local.isoformat(),
            "timezone": tz_name,
            "tasks": {
                "overdue_count": len(overdue),
                "today_count": len(due_today),
                "inbox_count": len(inbox),
                "overdue": [to_task_out(t).model_dump(mode="json") for t in overdue[:12]],
                "today": [to_task_out(t).model_dump(mode="json") for t in due_today[:15]],
                "inbox": [to_task_out(t).model_dump(mode="json") for t in inbox[:10]],
            },
            "habits_today": {
                "due_today_count": len(due_today_habits),
                "completed_today_count": len(completed_today_habits),
                "at_risk_streak_count": len(at_risk_habits),
                "habits": [
                    {
                        "id": str(h.id),
                        "title": h.title,
                        "cadence_type": h.cadence_type.value,
                        "direction": h.direction.value,
                        "today_status": h.today_status,
                        "today_value": h.today_value,
                        "current_period_status": h.current_period_status,
                        "current_period_value": h.current_period_value,
                        "current_period_target": h.current_period_target,
                        "unit": h.unit,
                        "current_streak": h.current_streak,
                        "streak_unit": h.streak_unit,
                        "can_freeze_previous_period": h.can_freeze_previous_period,
                    }
                    for h in habits_out[:10]
                ],
            },
            "goals": [
                {
                    "id": str(g.id),
                    "title": g.title,
                    "goal_type": g.goal_type,
                    "quarter": g.quarter.quarter_number if g.quarter else None,
                    "area_name": g.area.name if g.area else None,
                    "current_value": g.current_value,
                    "target_value": g.target_value,
                    "unit": g.unit,
                }
                for g in goals
            ],
            "calendar": {
                "connected": conn is not None,
                "events_today": cal_events,
                "free_slots_today": free_slots,
            },
            "leisure_counts": {
                "suggested_pending_approval": leisure_map.get(LeisureStatus.SUGGESTED.value, 0),
                "in_progress": leisure_map.get(LeisureStatus.IN_PROGRESS.value, 0),
                "paused": leisure_map.get(LeisureStatus.PAUSED.value, 0),
                "to_consume": leisure_map.get(LeisureStatus.TO_CONSUME.value, 0),
                "completed": leisure_map.get(LeisureStatus.COMPLETED.value, 0),
            },
        }


@mcp_server.tool()
def list_areas_and_projects(include_archived: bool = False) -> list[dict[str, Any]]:
    """List all Itera areas and their projects (with open task counts, color, sort_order,
    and goal links) so you can inspect taxonomy or obtain area_id / project_id.
    """
    with get_db_session() as db:
        areas = db.scalars(select(Area).order_by(Area.sort_order.asc(), Area.name.asc())).all()
        stmt = (
            select(Project)
            .options(joinedload(Project.goal))
            .order_by(Project.sort_order.asc(), Project.name.asc())
        )
        if not include_archived:
            stmt = stmt.where(Project.is_archived.is_(False))
        projects = db.scalars(stmt).all()
        counts = _get_project_task_counts(db)

        by_area: dict[uuid.UUID, list[dict[str, Any]]] = {}
        for p in projects:
            by_area.setdefault(p.area_id, []).append(
                {
                    "id": str(p.id),
                    "name": p.name,
                    "parent_id": str(p.parent_id) if p.parent_id else None,
                    "goal_id": str(p.goal_id) if p.goal_id else None,
                    "goal_title": p.goal.title if p.goal else None,
                    "color": p.color,
                    "is_archived": p.is_archived,
                    "sort_order": p.sort_order,
                    "task_count": counts.get(p.id, 0),
                }
            )
        return [
            {
                "id": str(a.id),
                "name": a.name,
                "slug": a.slug,
                "color": a.color,
                "projects": by_area.get(a.id, []),
            }
            for a in areas
        ]


@mcp_server.tool()
def create_project(
    name: str,
    area_id: str | None = None,
    parent_id: str | None = None,
    goal_id: str | None = None,
    color: str | None = None,
    sort_order: int = 0,
) -> dict[str, Any]:
    """Create a new Itera project or subproject. If parent_id is given and area_id is omitted,
    inherits the parent's area_id.
    """
    check_write_access()
    clean_name = name.strip()
    if not clean_name:
        raise ToolError("Project name cannot be empty")

    with get_db_session() as db:
        area_uuid = parse_uuid(area_id, "area_id")
        parent_uuid = parse_uuid(parent_id, "parent_id")
        goal_uuid = parse_uuid(goal_id, "goal_id")

        if parent_uuid is not None:
            parent = db.get(Project, parent_uuid)
            if parent is None:
                raise ToolError(f"Parent project not found: {parent_id}")
            if area_uuid is None:
                area_uuid = parent.area_id

        if area_uuid is None:
            raise ToolError("area_id is required when parent_id is not provided")
        if db.get(Area, area_uuid) is None:
            raise ToolError(f"Area not found: {area_id}")
        if goal_uuid is not None and db.get(Goal, goal_uuid) is None:
            raise ToolError(f"Goal not found: {goal_id}")

        project = Project(
            name=clean_name[:150],
            area_id=area_uuid,
            parent_id=parent_uuid,
            goal_id=goal_uuid,
            color=color.strip()[:20] if color and color.strip() else None,
            is_archived=False,
            sort_order=sort_order,
        )
        db.add(project)
        db.commit()
        loaded = db.scalar(
            select(Project).options(joinedload(Project.goal)).where(Project.id == project.id)
        )
        return _to_project_out(loaded or project, 0).model_dump(mode="json")


@mcp_server.tool()
def update_project(
    project_id: str,
    name: str | None = None,
    area_id: str | None = None,
    parent_id: str | None = None,
    goal_id: str | None = None,
    color: str | None = None,
    is_archived: bool | None = None,
    sort_order: int | None = None,
    clear_fields: list[str] | None = None,
) -> dict[str, Any]:
    """Partially update a project (rename, move area/parent, link goal, color, archive/restore).
    Pass nullable field names in clear_fields (allowed: parent_id, goal_id, color) to clear them.
    """
    check_write_access()
    pid = require_uuid(project_id, "project_id")
    to_clear = validate_clear_fields(clear_fields, {"parent_id", "goal_id", "color"})

    with get_db_session() as db:
        project = db.get(Project, pid)
        if project is None:
            raise ToolError(f"Project not found: {project_id}")

        if name is not None:
            clean_name = name.strip()
            if not clean_name:
                raise ToolError("Project name cannot be empty")
            project.name = clean_name[:150]

        if area_id is not None:
            area_uuid = require_uuid(area_id, "area_id")
            if db.get(Area, area_uuid) is None:
                raise ToolError(f"Area not found: {area_id}")
            project.area_id = area_uuid

        if "parent_id" in to_clear:
            project.parent_id = None
        elif parent_id is not None:
            parent_uuid = parse_uuid(parent_id, "parent_id")
            if parent_uuid == project.id:
                raise ToolError("Project cannot be its own parent")
            if parent_uuid is not None and db.get(Project, parent_uuid) is None:
                raise ToolError(f"Parent project not found: {parent_id}")
            project.parent_id = parent_uuid

        if "goal_id" in to_clear:
            project.goal_id = None
        elif goal_id is not None:
            goal_uuid = parse_uuid(goal_id, "goal_id")
            if goal_uuid is not None and db.get(Goal, goal_uuid) is None:
                raise ToolError(f"Goal not found: {goal_id}")
            project.goal_id = goal_uuid

        if "color" in to_clear:
            project.color = None
        elif color is not None:
            project.color = color.strip()[:20] or None

        if is_archived is not None:
            project.is_archived = is_archived
        if sort_order is not None:
            project.sort_order = sort_order

        db.commit()
        loaded = db.scalar(
            select(Project).options(joinedload(Project.goal)).where(Project.id == project.id)
        )
        counts = _get_project_task_counts(db)
        return _to_project_out(loaded or project, counts.get(project.id, 0)).model_dump(mode="json")


@mcp_server.tool()
def delete_project(project_id: str, confirm: bool = False) -> dict[str, Any]:
    """Permanently delete a project. Requires confirm=True.
    Prefer update_project(project_id=..., is_archived=True) for a safe reversible archive.
    """
    check_write_access()
    require_confirm(
        confirm,
        f"delete project {project_id}",
        safe_alternative="update_project(is_archived=True)",
    )
    pid = require_uuid(project_id, "project_id")
    with get_db_session() as db:
        project = db.get(Project, pid)
        if project is None:
            raise ToolError(f"Project not found: {project_id}")
        name = project.name
        db.delete(project)
        db.commit()
        return {"deleted": True, "project_id": str(pid), "name": name}
