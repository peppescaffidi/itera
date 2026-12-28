from __future__ import annotations

from typing import Any, Literal

from mcp.server.mcpserver.exceptions import ToolError
from pydantic import ValidationError
from sqlalchemy import delete, select, update
from sqlalchemy.orm import joinedload

from app.api.v1.annual_plans import _build_annual_plan_out
from app.mcp.helpers import (
    check_write_access,
    get_db_session,
    parse_date,
    parse_uuid,
    require_confirm,
    require_uuid,
    today_for_user,
    validate_clear_fields,
)
from app.mcp.instance import mcp_server
from app.models.annual_plan import DEFAULT_RETROSPECTIVE, AnnualPlan, Quarter
from app.models.area import Area
from app.models.goal import Goal
from app.models.project import Project
from app.models.task import Task
from app.models.wiki import WikiEntityLink
from app.schemas.annual_plan import QuarterOut
from app.schemas.goal import GoalCreate, SmartActionItem
from app.services.goals import build_goal_detail_out, build_goals_out, get_or_create_annual_plan

GoalStatusLiteral = Literal["active", "completed", "partial", "failed", "paused"]


def _serialize_goal_out(db_goal_out: Any, year: int | None = None) -> dict[str, Any]:
    data = db_goal_out.model_dump(mode="json")
    data["quarter"] = data.get("quarter_number")
    if year is not None:
        data["year"] = year
    return data


@mcp_server.tool()
def get_annual_plan(year: int | None = None) -> dict[str, Any]:
    """Read (or initialize if missing) the Annual Plan for a year (defaults to current year),
    including 3-5y vision, retrospective, principles, mission, year_title, quarters (Q1-Q4),
    and all linked goals.
    """
    with get_db_session() as db:
        target_year = year or today_for_user(db).year
        if target_year < 2000 or target_year > 2100:
            raise ToolError("year must be between 2000 and 2100")
        plan = db.scalar(select(AnnualPlan).where(AnnualPlan.year == target_year))
        if plan is None:
            # Read-only safe fallback: return empty plan structure if read-only, else create
            from app.mcp.context import current_mcp_principal

            principal = current_mcp_principal.get()
            if principal is not None and not principal.can_write:
                return {
                    "id": None,
                    "year": target_year,
                    "vision_3_5y": None,
                    "retrospective": dict(DEFAULT_RETROSPECTIVE),
                    "money_no_object": None,
                    "principles": None,
                    "mission": None,
                    "year_title": None,
                    "quarters": [],
                    "goals": [],
                }
            plan = get_or_create_annual_plan(db, target_year)
        return _build_annual_plan_out(db, plan).model_dump(mode="json")


@mcp_server.tool()
def update_annual_plan(
    year: int | None = None,
    vision_3_5y: str | None = None,
    retrospective: dict[str, str] | None = None,
    money_no_object: str | None = None,
    principles: str | None = None,
    mission: str | None = None,
    year_title: str | None = None,
    clear_fields: list[str] | None = None,
) -> dict[str, Any]:
    """Update an Annual Plan (merges retrospective keys). Use clear_fields to clear optional
    text fields (vision_3_5y, money_no_object, principles, mission, year_title).
    """
    check_write_access()
    to_clear = validate_clear_fields(
        clear_fields, {"vision_3_5y", "money_no_object", "principles", "mission", "year_title"}
    )
    with get_db_session() as db:
        target_year = year or today_for_user(db).year
        if target_year < 2000 or target_year > 2100:
            raise ToolError("year must be between 2000 and 2100")
        plan = get_or_create_annual_plan(db, target_year)

        for field_name, val in (
            ("vision_3_5y", vision_3_5y),
            ("money_no_object", money_no_object),
            ("principles", principles),
            ("mission", mission),
            ("year_title", year_title),
        ):
            if field_name in to_clear:
                setattr(plan, field_name, None)
            elif val is not None:
                setattr(plan, field_name, val[:255] if field_name == "year_title" else val)

        if retrospective is not None:
            merged = {**DEFAULT_RETROSPECTIVE, **(plan.retrospective or {}), **retrospective}
            plan.retrospective = merged

        db.commit()
        db.refresh(plan)
        return _build_annual_plan_out(db, plan).model_dump(mode="json")


@mcp_server.tool()
def update_quarter(
    quarter_number: int,
    year: int | None = None,
    theme: str | None = None,
    notes: str | None = None,
    clear_fields: list[str] | None = None,
) -> dict[str, Any]:
    """Update theme and notes for a quarter (quarter_number 1..4) of the given year."""
    check_write_access()
    if quarter_number < 1 or quarter_number > 4:
        raise ToolError("quarter_number must be between 1 and 4")
    to_clear = validate_clear_fields(clear_fields, {"theme", "notes"})

    with get_db_session() as db:
        target_year = year or today_for_user(db).year
        plan = get_or_create_annual_plan(db, target_year)
        quarter = db.scalar(
            select(Quarter).where(
                Quarter.annual_plan_id == plan.id,
                Quarter.quarter_number == quarter_number,
            )
        )
        if quarter is None:
            raise ToolError(f"Quarter Q{quarter_number} not found for {target_year}")

        if "theme" in to_clear:
            quarter.theme = None
        elif theme is not None:
            quarter.theme = theme[:255]

        if "notes" in to_clear:
            quarter.notes = None
        elif notes is not None:
            quarter.notes = notes

        db.commit()
        db.refresh(quarter)
        return QuarterOut.model_validate(quarter).model_dump(mode="json")


@mcp_server.tool()
def list_goals(
    year: int | None = None,
    quarter_id: str | None = None,
    area_id: str | None = None,
    goal_type: Literal["milestone", "habit"] | None = None,
    status: GoalStatusLiteral | None = "active",
) -> list[dict[str, Any]]:
    """List annual and quarterly goals in Itera, with smart_actions and linked counts."""
    with get_db_session() as db:
        target_year = year or today_for_user(db).year
        stmt = (
            select(Goal)
            .join(AnnualPlan)
            .options(joinedload(Goal.quarter), joinedload(Goal.area))
            .where(AnnualPlan.year == target_year)
            .order_by(Goal.priority_order.asc(), Goal.created_at.asc())
        )
        if status is not None:
            stmt = stmt.where(Goal.status == status)
        quarter_uuid = parse_uuid(quarter_id, "quarter_id")
        if quarter_uuid is not None:
            stmt = stmt.where(Goal.quarter_id == quarter_uuid)
        area_uuid = parse_uuid(area_id, "area_id")
        if area_uuid is not None:
            stmt = stmt.where(Goal.area_id == area_uuid)
        if goal_type is not None:
            stmt = stmt.where(Goal.goal_type == goal_type)

        goals = db.scalars(stmt).all()
        built = build_goals_out(db, goals)
        return [_serialize_goal_out(g, year=target_year) for g in built]


@mcp_server.tool()
def get_goal(goal_id: str) -> dict[str, Any]:
    """Read full details of a goal, including linked projects, tasks, habits, and leisure items."""
    gid = require_uuid(goal_id, "goal_id")
    with get_db_session() as db:
        goal = db.scalar(
            select(Goal)
            .options(joinedload(Goal.quarter), joinedload(Goal.area), joinedload(Goal.annual_plan))
            .where(Goal.id == gid)
        )
        if goal is None:
            raise ToolError(f"Goal not found: {goal_id}")
        yr = goal.annual_plan.year if goal.annual_plan else None
        return _serialize_goal_out(build_goal_detail_out(db, goal), year=yr)


@mcp_server.tool()
def create_goal(
    title: str,
    description: str | None = None,
    expected_outcome: str | None = None,
    outcome_notes: str | None = None,
    year: int | None = None,
    quarter_id: str | None = None,
    quarter_number: int | None = None,
    area_id: str | None = None,
    goal_type: Literal["milestone", "habit"] = "milestone",
    priority_order: int = 0,
    target_value: float | None = None,
    current_value: float = 0.0,
    unit: str | None = None,
    deadline: str | None = None,
    smart_actions: list[dict[str, Any]] | None = None,
    status: GoalStatusLiteral = "active",
) -> dict[str, Any]:
    """Create a new annual or quarterly goal in Itera (use quarter_id or quarter_number 1..4)."""
    check_write_access()
    with get_db_session() as db:
        target_year = year or today_for_user(db).year
        plan = get_or_create_annual_plan(db, target_year)

        q_uuid = parse_uuid(quarter_id, "quarter_id")
        if q_uuid is None and quarter_number is not None:
            if quarter_number < 1 or quarter_number > 4:
                raise ToolError("quarter_number must be between 1 and 4")
            q_row = db.scalar(
                select(Quarter).where(
                    Quarter.annual_plan_id == plan.id,
                    Quarter.quarter_number == quarter_number,
                )
            )
            if q_row is None:
                raise ToolError(f"Quarter Q{quarter_number} not found for {target_year}")
            q_uuid = q_row.id
        elif q_uuid is not None and db.get(Quarter, q_uuid) is None:
            raise ToolError(f"Quarter not found: {quarter_id}")

        area_uuid = parse_uuid(area_id, "area_id")
        if area_uuid is not None and db.get(Area, area_uuid) is None:
            raise ToolError(f"Area not found: {area_id}")

        parsed_actions: list[SmartActionItem] = []
        if smart_actions is not None:
            try:
                parsed_actions = [SmartActionItem.model_validate(a) for a in smart_actions]
            except ValidationError as exc:
                raise ToolError(f"Invalid smart_actions: {exc}") from exc

        try:
            payload = GoalCreate(
                title=title,
                description=description,
                expected_outcome=expected_outcome,
                outcome_notes=outcome_notes,
                annual_plan_id=plan.id,
                year=target_year,
                quarter_id=q_uuid,
                area_id=area_uuid,
                goal_type=goal_type,
                priority_order=priority_order,
                target_value=target_value,
                current_value=current_value,
                unit=unit,
                deadline=parse_date(deadline, "deadline"),
                smart_actions=parsed_actions,
                status=status,
            )
        except ValidationError as exc:
            raise ToolError(f"Invalid goal data: {exc}") from exc

        goal = Goal(
            annual_plan_id=plan.id,
            quarter_id=payload.quarter_id,
            area_id=payload.area_id,
            title=payload.title,
            description=payload.description,
            expected_outcome=payload.expected_outcome,
            outcome_notes=payload.outcome_notes,
            goal_type=payload.goal_type,
            priority_order=payload.priority_order,
            target_value=payload.target_value,
            current_value=payload.current_value,
            unit=payload.unit,
            deadline=payload.deadline,
            smart_actions=[a.model_dump() for a in payload.smart_actions],
            status=payload.status,
        )
        db.add(goal)
        db.commit()
        loaded = db.scalar(
            select(Goal)
            .options(joinedload(Goal.quarter), joinedload(Goal.area))
            .where(Goal.id == goal.id)
        )
        return _serialize_goal_out(build_goals_out(db, [loaded or goal])[0], year=target_year)


@mcp_server.tool()
def update_goal(
    goal_id: str,
    title: str | None = None,
    description: str | None = None,
    expected_outcome: str | None = None,
    outcome_notes: str | None = None,
    quarter_id: str | None = None,
    area_id: str | None = None,
    goal_type: Literal["milestone", "habit"] | None = None,
    priority_order: int | None = None,
    target_value: float | None = None,
    current_value: float | None = None,
    unit: str | None = None,
    deadline: str | None = None,
    smart_actions: list[dict[str, Any]] | None = None,
    status: GoalStatusLiteral | None = None,
    clear_fields: list[str] | None = None,
) -> dict[str, Any]:
    """Partially update a goal (progress, smart_actions, deadline, status, quarter/area).
    Use clear_fields to clear optional fields (description, expected_outcome, outcome_notes,
    quarter_id, area_id, target_value, unit, deadline).
    """
    check_write_access()
    gid = require_uuid(goal_id, "goal_id")
    to_clear = validate_clear_fields(
        clear_fields,
        {
            "description",
            "expected_outcome",
            "outcome_notes",
            "quarter_id",
            "area_id",
            "target_value",
            "unit",
            "deadline",
        },
    )
    with get_db_session() as db:
        goal = db.get(Goal, gid)
        if goal is None:
            raise ToolError(f"Goal not found: {goal_id}")

        if title is not None:
            clean_title = title.strip()
            if not clean_title:
                raise ToolError("Goal title cannot be empty")
            goal.title = clean_title[:255]

        if "description" in to_clear:
            goal.description = None
        elif description is not None:
            goal.description = description

        if "expected_outcome" in to_clear:
            goal.expected_outcome = None
        elif expected_outcome is not None:
            goal.expected_outcome = expected_outcome

        if "outcome_notes" in to_clear:
            goal.outcome_notes = None
        elif outcome_notes is not None:
            goal.outcome_notes = outcome_notes

        if "quarter_id" in to_clear:
            goal.quarter_id = None
        elif quarter_id is not None:
            q_uuid = parse_uuid(quarter_id, "quarter_id")
            if q_uuid is not None and db.get(Quarter, q_uuid) is None:
                raise ToolError(f"Quarter not found: {quarter_id}")
            goal.quarter_id = q_uuid

        if "area_id" in to_clear:
            goal.area_id = None
        elif area_id is not None:
            a_uuid = parse_uuid(area_id, "area_id")
            if a_uuid is not None and db.get(Area, a_uuid) is None:
                raise ToolError(f"Area not found: {area_id}")
            goal.area_id = a_uuid

        if goal_type is not None:
            goal.goal_type = goal_type
        if priority_order is not None:
            goal.priority_order = priority_order

        if "target_value" in to_clear:
            goal.target_value = None
        elif target_value is not None:
            goal.target_value = target_value

        if current_value is not None:
            if current_value < 0:
                raise ToolError("current_value must be >= 0")
            goal.current_value = current_value

        if "unit" in to_clear:
            goal.unit = None
        elif unit is not None:
            goal.unit = unit[:64]

        if "deadline" in to_clear:
            goal.deadline = None
        elif deadline is not None:
            goal.deadline = parse_date(deadline, "deadline")

        if smart_actions is not None:
            try:
                validated_actions = [SmartActionItem.model_validate(a) for a in smart_actions]
            except ValidationError as exc:
                raise ToolError(f"Invalid smart_actions: {exc}") from exc
            goal.smart_actions = [a.model_dump() for a in validated_actions]

        if status is not None:
            goal.status = status

        db.commit()
        loaded = db.scalar(
            select(Goal)
            .options(joinedload(Goal.quarter), joinedload(Goal.area), joinedload(Goal.annual_plan))
            .where(Goal.id == goal.id)
        )
        yr = loaded.annual_plan.year if loaded and loaded.annual_plan else None
        return _serialize_goal_out(build_goals_out(db, [loaded or goal])[0], year=yr)


@mcp_server.tool()
def delete_goal(goal_id: str, confirm: bool = False) -> dict[str, Any]:
    """Permanently delete a goal and unlink any projects/tasks referencing it.
    Requires confirm=True. Prefer update_goal(status='paused') to pause without deleting.
    """
    check_write_access()
    require_confirm(
        confirm,
        f"delete goal {goal_id}",
        safe_alternative="update_goal(status='paused')",
    )
    gid = require_uuid(goal_id, "goal_id")
    with get_db_session() as db:
        goal = db.get(Goal, gid)
        if goal is None:
            raise ToolError(f"Goal not found: {goal_id}")
        title = goal.title
        db.execute(update(Project).where(Project.goal_id == gid).values(goal_id=None))
        db.execute(update(Task).where(Task.goal_id == gid).values(goal_id=None))
        db.execute(
            delete(WikiEntityLink).where(
                WikiEntityLink.entity_type == "goal",
                WikiEntityLink.entity_id == gid,
            )
        )
        db.delete(goal)
        db.commit()
        return {"deleted": True, "goal_id": str(gid), "title": title}
