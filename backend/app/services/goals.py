import uuid
from collections import defaultdict
from collections.abc import Sequence

from sqlalchemy import or_, select
from sqlalchemy.orm import Session, joinedload

from app.models.annual_plan import DEFAULT_RETROSPECTIVE, AnnualPlan, Quarter
from app.models.goal import Goal
from app.models.project import Project
from app.models.task import Task, TaskStatus
from app.schemas.goal import GoalOut, SmartActionItem


def get_or_create_annual_plan(db: Session, year: int) -> AnnualPlan:
    """Get or idempotently create an AnnualPlan with 4 Quarters (Q1..Q4)."""
    plan = db.scalar(
        select(AnnualPlan).options(joinedload(AnnualPlan.quarters)).where(AnnualPlan.year == year)
    )
    if plan is not None:
        existing_q = {q.quarter_number for q in plan.quarters}
        created_q = False
        for q_num in range(1, 5):
            if q_num not in existing_q:
                db.add(Quarter(annual_plan_id=plan.id, quarter_number=q_num))
                created_q = True
        if created_q:
            db.commit()
            db.refresh(plan)
        return plan

    plan = AnnualPlan(year=year, retrospective=dict(DEFAULT_RETROSPECTIVE))
    db.add(plan)
    db.flush()
    for q_num in range(1, 5):
        db.add(Quarter(annual_plan_id=plan.id, quarter_number=q_num))
    db.commit()
    db.refresh(plan)
    return plan


def build_goals_out(db: Session, goals: Sequence[Goal]) -> list[GoalOut]:
    """Serialize Goal models with linked project/task counts (no double-counting)."""
    if not goals:
        return []

    goal_ids = [g.id for g in goals]

    linked_projects = db.execute(
        select(Project.id, Project.goal_id).where(Project.goal_id.in_(goal_ids))
    ).all()
    proj_count_by_goal: dict[uuid.UUID, int] = defaultdict(int)
    proj_to_goal: dict[uuid.UUID, uuid.UUID] = {}
    for proj_id, g_id in linked_projects:
        if g_id is not None:
            proj_count_by_goal[g_id] += 1
            proj_to_goal[proj_id] = g_id

    task_filters = [Task.goal_id.in_(goal_ids)]
    if proj_to_goal:
        task_filters.append(Task.project_id.in_(list(proj_to_goal.keys())))

    linked_tasks = db.execute(
        select(Task.id, Task.goal_id, Task.project_id, Task.status).where(or_(*task_filters))
    ).all()

    tasks_count_by_goal: dict[uuid.UUID, int] = defaultdict(int)
    completed_count_by_goal: dict[uuid.UUID, int] = defaultdict(int)
    for _task_id, t_goal_id, t_proj_id, t_status in linked_tasks:
        effective_goals: set[uuid.UUID] = set()
        if t_goal_id in goal_ids:
            effective_goals.add(t_goal_id)
        if t_proj_id is not None and t_proj_id in proj_to_goal:
            effective_goals.add(proj_to_goal[t_proj_id])

        for g_id in effective_goals:
            tasks_count_by_goal[g_id] += 1
            if t_status == TaskStatus.DONE.value:
                completed_count_by_goal[g_id] += 1

    result: list[GoalOut] = []
    for goal in goals:
        actions = [SmartActionItem.model_validate(item) for item in (goal.smart_actions or [])]
        result.append(
            GoalOut(
                id=goal.id,
                annual_plan_id=goal.annual_plan_id,
                quarter_id=goal.quarter_id,
                quarter_number=goal.quarter.quarter_number if goal.quarter else None,
                area_id=goal.area_id,
                area_name=goal.area.name if goal.area else None,
                title=goal.title,
                description=goal.description,
                goal_type=goal.goal_type,
                priority_order=goal.priority_order,
                target_value=goal.target_value,
                current_value=goal.current_value,
                unit=goal.unit,
                deadline=goal.deadline,
                smart_actions=actions,
                status=goal.status,
                linked_projects_count=proj_count_by_goal.get(goal.id, 0),
                linked_tasks_count=tasks_count_by_goal.get(goal.id, 0),
                completed_tasks_count=completed_count_by_goal.get(goal.id, 0),
                created_at=goal.created_at,
                updated_at=goal.updated_at,
            )
        )
    return result
