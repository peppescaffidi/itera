from __future__ import annotations

from datetime import UTC, datetime
from typing import Any, Literal

from mcp.server.mcpserver.exceptions import ToolError
from pydantic import ValidationError
from sqlalchemy import delete, select, update
from sqlalchemy.orm import joinedload

from app.api.v1.annual_plans import _build_annual_plan_out
from app.mcp.context import current_mcp_principal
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
from app.models.task import Task, TaskStatus
from app.models.wiki import WikiEntityLink
from app.schemas.annual_plan import (
    AnnualGuidelines,
    AnnualPlanOut,
    AntiFailureRule,
    MicroGoalItem,
    NonNegotiableItem,
    ObstacleItem,
    OnePagerOut,
    QuarterlyReviewUpdateRequest,
    RetrospectiveAreaEntry,
    WishItem,
)
from app.schemas.goal import GoalCreate, SmartActionItem
from app.services.annual_plans import (
    _active_quarter_for_year,
    _build_learnn_ai_prompt,
    _build_one_pager_markdown,
    build_annual_plan_one_pager,
    build_quarter_out,
)
from app.services.goals import (
    build_goal_detail_out,
    build_goals_out,
    enforce_domino_uniqueness,
    get_or_create_annual_plan,
    sync_smart_action_tasks_on_goal_update,
)
from app.services.task_completion import load_task_out

GoalStatusLiteral = Literal["active", "completed", "partial", "failed", "paused", "someday"]


def _serialize_goal_out(db_goal_out: Any, year: int | None = None) -> dict[str, Any]:
    data = db_goal_out.model_dump(mode="json")
    data["quarter"] = data.get("quarter_number")
    if year is not None:
        data["year"] = year
    return data


def _empty_readonly_annual_plan(target_year: int) -> dict[str, Any]:
    return {
        "id": None,
        "year": target_year,
        "vision_3_5y": None,
        "retrospective": dict(DEFAULT_RETROSPECTIVE),
        "money_no_object": None,
        "principles": None,
        "mission": None,
        "year_title": None,
        "wishes": [],
        "retrospective_areas": {},
        "top_lessons": [],
        "obstacles": [],
        "anti_failure_rule": None,
        "principles_list": [],
        "non_negotiables": [],
        "guidelines": AnnualGuidelines().model_dump(mode="json"),
        "quarters": [],
        "goals": [],
    }


@mcp_server.tool()
def get_annual_plan(year: int | None = None) -> dict[str, Any]:
    """Read (or initialize if missing) the Annual Plan for a year (defaults to current year),
    including 3-5y vision, retrospective, wishes, obstacles, anti_failure_rule, principles,
    non_negotiables (with live Habit summaries), guidelines, quarters (Q1-Q4), and goals.
    """
    with get_db_session() as db:
        target_year = year or today_for_user(db).year
        if target_year < 2000 or target_year > 2100:
            raise ToolError("year must be between 2000 and 2100")
        plan = db.scalar(select(AnnualPlan).where(AnnualPlan.year == target_year))
        if plan is None:
            principal = current_mcp_principal.get()
            if principal is not None and not principal.can_write:
                return _empty_readonly_annual_plan(target_year)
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
    wishes: list[dict[str, Any]] | None = None,
    retrospective_areas: dict[str, dict[str, Any]] | None = None,
    top_lessons: list[str] | None = None,
    obstacles: list[dict[str, Any]] | None = None,
    anti_failure_rule: dict[str, Any] | None = None,
    principles_list: list[str] | None = None,
    non_negotiables: list[dict[str, Any]] | None = None,
    guidelines: dict[str, Any] | None = None,
    clear_fields: list[str] | None = None,
) -> dict[str, Any]:
    """Update an Annual Plan (merges retrospective keys) including all 4-phase framework fields.
    Use clear_fields to clear optional fields (vision_3_5y, money_no_object, principles,
    mission, year_title, wishes, retrospective_areas, top_lessons, obstacles,
    anti_failure_rule, principles_list, non_negotiables, guidelines).
    """
    check_write_access()
    to_clear = validate_clear_fields(
        clear_fields,
        {
            "vision_3_5y",
            "money_no_object",
            "principles",
            "mission",
            "year_title",
            "wishes",
            "retrospective_areas",
            "top_lessons",
            "obstacles",
            "anti_failure_rule",
            "principles_list",
            "non_negotiables",
            "guidelines",
        },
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

        try:
            if "wishes" in to_clear:
                plan.wishes = []
            elif wishes is not None:
                plan.wishes = [WishItem.model_validate(w).model_dump(mode="json") for w in wishes]

            if "retrospective_areas" in to_clear:
                plan.retrospective_areas = {}
            elif retrospective_areas is not None:
                plan.retrospective_areas = {
                    k: RetrospectiveAreaEntry.model_validate(v).model_dump(mode="json")
                    for k, v in retrospective_areas.items()
                }

            if "top_lessons" in to_clear:
                plan.top_lessons = []
            elif top_lessons is not None:
                plan.top_lessons = [str(item) for item in top_lessons]

            if "obstacles" in to_clear:
                plan.obstacles = []
            elif obstacles is not None:
                plan.obstacles = [
                    ObstacleItem.model_validate(o).model_dump(mode="json") for o in obstacles
                ]

            if "anti_failure_rule" in to_clear:
                plan.anti_failure_rule = None
            elif anti_failure_rule is not None:
                plan.anti_failure_rule = AntiFailureRule.model_validate(
                    anti_failure_rule
                ).model_dump(mode="json")

            if "principles_list" in to_clear:
                plan.principles_list = []
            elif principles_list is not None:
                plan.principles_list = [str(item) for item in principles_list]

            if "non_negotiables" in to_clear:
                plan.non_negotiables = []
            elif non_negotiables is not None:
                plan.non_negotiables = [
                    NonNegotiableItem.model_validate(nn).model_dump(
                        mode="json", exclude={"habit_summary"}
                    )
                    for nn in non_negotiables
                ]

            if "guidelines" in to_clear:
                plan.guidelines = {}
            elif guidelines is not None:
                plan.guidelines = AnnualGuidelines.model_validate(guidelines).model_dump(
                    mode="json"
                )
        except ValidationError as exc:
            raise ToolError(f"Invalid annual plan data: {exc}") from exc

        db.commit()
        db.refresh(plan)
        return _build_annual_plan_out(db, plan).model_dump(mode="json")


@mcp_server.tool()
def update_quarter(
    quarter_number: int,
    year: int | None = None,
    theme: str | None = None,
    notes: str | None = None,
    primary_goal_id: str | None = None,
    micro_goals: list[dict[str, Any]] | None = None,
    weekly_hours_budget: float | None = None,
    review_date: str | None = None,
    clear_fields: list[str] | None = None,
) -> dict[str, Any]:
    """Update theme, notes, primary_goal_id, micro_goals, weekly_hours_budget, and review_date
    for a quarter (quarter_number 1..4) of the given year.
    """
    check_write_access()
    if quarter_number < 1 or quarter_number > 4:
        raise ToolError("quarter_number must be between 1 and 4")
    to_clear = validate_clear_fields(
        clear_fields,
        {"theme", "notes", "primary_goal_id", "micro_goals", "weekly_hours_budget", "review_date"},
    )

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

        if "primary_goal_id" in to_clear:
            quarter.primary_goal_id = None
        elif primary_goal_id is not None:
            pg_uuid = require_uuid(primary_goal_id, "primary_goal_id")
            goal = db.get(Goal, pg_uuid)
            if goal is None or goal.annual_plan_id != plan.id:
                raise ToolError(f"Primary goal not found in plan: {primary_goal_id}")
            quarter.primary_goal_id = pg_uuid

        if "micro_goals" in to_clear:
            quarter.micro_goals = []
        elif micro_goals is not None:
            try:
                quarter.micro_goals = [
                    MicroGoalItem.model_validate(m).model_dump(mode="json") for m in micro_goals
                ]
            except ValidationError as exc:
                raise ToolError(f"Invalid micro_goals: {exc}") from exc

        if "weekly_hours_budget" in to_clear:
            quarter.weekly_hours_budget = None
        elif weekly_hours_budget is not None:
            if weekly_hours_budget < 0:
                raise ToolError("weekly_hours_budget must be >= 0")
            quarter.weekly_hours_budget = weekly_hours_budget

        if "review_date" in to_clear:
            quarter.review_date = None
        elif review_date is not None:
            quarter.review_date = parse_date(review_date, "review_date")

        db.commit()
        db.refresh(quarter)
        goals = db.scalars(select(Goal).where(Goal.annual_plan_id == plan.id)).all()
        return build_quarter_out(quarter, goals).model_dump(mode="json")


@mcp_server.tool()
def update_quarterly_review(
    quarter_number: int,
    year: int | None = None,
    status: Literal["draft", "completed"] | None = None,
    free_writing: str | None = None,
    goal_assessments: list[dict[str, Any]] | None = None,
    wins: list[str] | None = None,
    challenges: list[str] | None = None,
    feelings_and_title_check: str | None = None,
    mentors_and_vision: str | None = None,
    apply_goal_moves: bool = False,
) -> dict[str, Any]:
    """Save or complete the 90-minute quarterly review for Q1..Q4, optionally moving goals
    to another quarter or to 'someday' when apply_goal_moves=True.
    """
    check_write_access()
    if quarter_number < 1 or quarter_number > 4:
        raise ToolError("quarter_number must be between 1 and 4")

    raw_payload: dict[str, Any] = {"apply_goal_moves": apply_goal_moves}
    if status is not None:
        raw_payload["status"] = status
    if free_writing is not None:
        raw_payload["free_writing"] = free_writing
    if goal_assessments is not None:
        raw_payload["goal_assessments"] = goal_assessments
    if wins is not None:
        raw_payload["wins"] = wins
    if challenges is not None:
        raw_payload["challenges"] = challenges
    if feelings_and_title_check is not None:
        raw_payload["feelings_and_title_check"] = feelings_and_title_check
    if mentors_and_vision is not None:
        raw_payload["mentors_and_vision"] = mentors_and_vision

    try:
        payload = QuarterlyReviewUpdateRequest.model_validate(raw_payload)
    except ValidationError as exc:
        raise ToolError(f"Invalid quarterly review data: {exc}") from exc

    with get_db_session() as db:
        target_year = year or today_for_user(db).year
        plan = get_or_create_annual_plan(db, target_year)
        quarters = db.scalars(
            select(Quarter).where(Quarter.annual_plan_id == plan.id)
        ).all()
        quarter = next((q for q in quarters if q.quarter_number == quarter_number), None)
        if quarter is None:
            raise ToolError(f"Quarter Q{quarter_number} not found for {target_year}")

        review_data = payload.model_dump(mode="json", exclude={"apply_goal_moves"})
        if payload.status == "completed" and not review_data.get("completed_at"):
            existing_completed = (quarter.quarterly_review or {}).get("completed_at")
            review_data["completed_at"] = existing_completed or datetime.now(UTC).isoformat()

        quarter.quarterly_review = review_data

        if payload.apply_goal_moves and payload.goal_assessments:
            quarter_by_num = {q.quarter_number: q for q in quarters}
            for assessment in payload.goal_assessments:
                goal = db.get(Goal, assessment.goal_id)
                if goal is None or goal.annual_plan_id != plan.id:
                    continue
                if assessment.moved_to_someday:
                    goal.status = "someday"
                elif assessment.moved_to_quarter is not None:
                    target_q = quarter_by_num.get(assessment.moved_to_quarter)
                    if target_q is not None:
                        goal.quarter_id = target_q.id

        db.commit()
        db.refresh(quarter)
        goals = db.scalars(select(Goal).where(Goal.annual_plan_id == plan.id)).all()
        return build_quarter_out(quarter, goals).model_dump(mode="json")


@mcp_server.tool()
def get_annual_plan_one_pager(year: int | None = None) -> dict[str, Any]:
    """Read the Passo 6 'Il mio anno su una pagina' summary, readiness checklist,
    Learnn AI prompt, and formatted Markdown for a year (read-only safe).
    """
    with get_db_session() as db:
        target_year = year or today_for_user(db).year
        if target_year < 2000 or target_year > 2100:
            raise ToolError("year must be between 2000 and 2100")

        plan = db.scalar(select(AnnualPlan).where(AnnualPlan.year == target_year))
        if plan is None:
            principal = current_mcp_principal.get()
            if principal is not None and not principal.can_write:
                now = datetime.now(UTC)
                empty_plan = AnnualPlanOut(
                    id=require_uuid("00000000-0000-0000-0000-000000000000", "id"),
                    year=target_year,
                    retrospective=dict(DEFAULT_RETROSPECTIVE),
                    created_at=now,
                    updated_at=now,
                )
                active_q = _active_quarter_for_year(target_year, today_for_user(db))
                learnn_prompt = _build_learnn_ai_prompt(empty_plan, [])
                markdown = _build_one_pager_markdown(
                    plan_out=empty_plan,
                    active_q_num=active_q,
                    domino_goal=None,
                    non_someday_goals=[],
                    someday_goals=[],
                    active_actions=[],
                    checklist=[],
                )
                return OnePagerOut(
                    year=target_year,
                    active_quarter_number=active_q,
                    learnn_ai_prompt=learnn_prompt,
                    markdown=markdown,
                ).model_dump(mode="json")

        return build_annual_plan_one_pager(db, target_year).model_dump(mode="json")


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
    is_domino: bool = False,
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
                is_domino=is_domino,
                target_value=target_value,
                current_value=current_value,
                unit=unit,
                deadline=parse_date(deadline, "deadline"),
                smart_actions=parsed_actions,
                status=status,
            )
        except ValidationError as exc:
            raise ToolError(f"Invalid goal data: {exc}") from exc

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
            annual_plan_id=plan.id,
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
            enforce_domino_uniqueness(db, plan.id, goal.id)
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
    is_domino: bool | None = None,
    target_value: float | None = None,
    current_value: float | None = None,
    unit: str | None = None,
    deadline: str | None = None,
    smart_actions: list[dict[str, Any]] | None = None,
    status: GoalStatusLiteral | None = None,
    clear_fields: list[str] | None = None,
) -> dict[str, Any]:
    """Partially update a goal (progress, smart_actions, deadline, status, is_domino, quarter/area).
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
        if is_domino is not None:
            goal.is_domino = is_domino
            if is_domino:
                enforce_domino_uniqueness(db, goal.annual_plan_id, goal.id)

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
            goal.smart_actions = sync_smart_action_tasks_on_goal_update(
                db, goal.smart_actions or [], validated_actions
            )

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
def reorder_goals(goal_ids: list[str]) -> list[dict[str, Any]]:
    """Atomically update priority_order (0..N-1) for the provided list of goal IDs."""
    check_write_access()
    if not goal_ids:
        return []
    parsed_ids = [require_uuid(gid, "goal_ids") for gid in goal_ids]

    with get_db_session() as db:
        goals = db.scalars(
            select(Goal)
            .options(joinedload(Goal.quarter), joinedload(Goal.area), joinedload(Goal.annual_plan))
            .where(Goal.id.in_(parsed_ids))
        ).all()
        by_id = {g.id: g for g in goals}
        ordered: list[Goal] = []
        for idx, gid in enumerate(parsed_ids):
            goal = by_id.get(gid)
            if goal is None:
                raise ToolError(f"Goal not found: {gid}")
            goal.priority_order = idx
            ordered.append(goal)

        db.commit()
        built = build_goals_out(db, ordered)
        return [
            _serialize_goal_out(g_out, year=g.annual_plan.year if g.annual_plan else None)
            for g, g_out in zip(ordered, built, strict=True)
        ]


@mcp_server.tool()
def link_smart_action_to_task(
    goal_id: str,
    action_id: str,
    task_id: str | None = None,
) -> dict[str, Any]:
    """Create a new GTD Task or link an existing Task to a Goal's SMART action."""
    check_write_access()
    gid = require_uuid(goal_id, "goal_id")
    req_task_uuid = parse_uuid(task_id, "task_id")

    with get_db_session() as db:
        goal = db.scalar(
            select(Goal)
            .options(joinedload(Goal.quarter), joinedload(Goal.area), joinedload(Goal.annual_plan))
            .where(Goal.id == gid)
        )
        if goal is None:
            raise ToolError(f"Goal not found: {goal_id}")

        raw_actions = list(goal.smart_actions or [])
        target_idx = next(
            (i for i, item in enumerate(raw_actions) if str(item.get("id")) == action_id),
            None,
        )
        if target_idx is None:
            raise ToolError(f"Smart action not found: {action_id}")

        action_item = SmartActionItem.model_validate(raw_actions[target_idx])
        if req_task_uuid is not None:
            task = db.get(Task, req_task_uuid)
            if task is None:
                raise ToolError(f"Task not found: {task_id}")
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

        loaded_goal = db.scalar(
            select(Goal)
            .options(joinedload(Goal.quarter), joinedload(Goal.area), joinedload(Goal.annual_plan))
            .where(Goal.id == gid)
        )
        yr = loaded_goal.annual_plan.year if loaded_goal and loaded_goal.annual_plan else None
        return {
            "goal": _serialize_goal_out(build_goal_detail_out(db, loaded_goal or goal), year=yr),
            "task": load_task_out(db, task).model_dump(mode="json"),
        }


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
            update(Quarter).where(Quarter.primary_goal_id == gid).values(primary_goal_id=None)
        )
        db.execute(
            delete(WikiEntityLink).where(
                WikiEntityLink.entity_type == "goal",
                WikiEntityLink.entity_id == gid,
            )
        )
        db.delete(goal)
        db.commit()
        return {"deleted": True, "goal_id": str(gid), "title": title}
