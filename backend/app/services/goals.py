import uuid
from collections import defaultdict
from collections.abc import Sequence
from datetime import date

from sqlalchemy import or_, select, update
from sqlalchemy.orm import Session, joinedload

from app.core.extensions import get_task_query_options
from app.models.annual_plan import DEFAULT_RETROSPECTIVE, AnnualPlan, Quarter
from app.models.goal import Goal
from app.models.habit import Habit, HabitStatus
from app.models.leisure import LeisureItem
from app.models.place import Place
from app.models.project import Project
from app.models.task import Task, TaskStatus
from app.schemas.goal import (
    GoalDetailOut,
    GoalLinkedHabitOut,
    GoalLinkedLeisureOut,
    GoalLinkedProjectOut,
    GoalOut,
    SmartActionItem,
)
from app.services.habits import build_habits_out
from app.services.task_completion import mark_task_done, reopen_task, to_task_out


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
        select(Project.id, Project.goal_id).where(
            Project.goal_id.in_(goal_ids),
            Project.is_archived.is_(False),
        )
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
        select(Task.id, Task.goal_id, Task.project_id, Task.status).where(
            or_(*task_filters),
            Task.status != TaskStatus.ARCHIVED.value,
        )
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
                expected_outcome=goal.expected_outcome,
                outcome_notes=goal.outcome_notes,
                goal_type=goal.goal_type,
                priority_order=goal.priority_order,
                is_domino=goal.is_domino,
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


def _task_sort_key(task: Task) -> tuple[int, int, date, float]:
    """Order incomplete tasks first, then priority desc, due_date asc, created_at desc."""
    is_done = 1 if task.status == TaskStatus.DONE.value else 0
    return (
        is_done,
        -(task.priority or 0),
        task.due_date or date.max,
        -task.created_at.timestamp(),
    )


def build_goal_detail_out(db: Session, goal: Goal) -> GoalDetailOut:
    """Build full GoalDetailOut with active linked projects, tasks, habits, and leisure items."""
    goal_out = build_goals_out(db, [goal])[0]

    projects = db.scalars(
        select(Project)
        .options(joinedload(Project.area))
        .where(Project.goal_id == goal.id, Project.is_archived.is_(False))
        .order_by(Project.sort_order.asc(), Project.created_at.asc())
    ).all()
    active_project_ids = [p.id for p in projects]

    task_filters = [Task.goal_id == goal.id]
    if active_project_ids:
        task_filters.append(Task.project_id.in_(active_project_ids))

    raw_tasks = (
        db.scalars(
            select(Task)
            .options(
                joinedload(Task.area),
                joinedload(Task.project),
                joinedload(Task.goal),
                joinedload(Task.habit),
                joinedload(Task.place).joinedload(Place.area),
                *get_task_query_options(),
            )
            .where(or_(*task_filters), Task.status != TaskStatus.ARCHIVED.value)
        )
        .unique()
        .all()
    )

    seen_task_ids: set[uuid.UUID] = set()
    deduped_tasks: list[Task] = []
    for task in raw_tasks:
        if task.id not in seen_task_ids:
            seen_task_ids.add(task.id)
            deduped_tasks.append(task)
    deduped_tasks.sort(key=_task_sort_key)

    proj_tasks_total: dict[uuid.UUID, int] = defaultdict(int)
    proj_tasks_done: dict[uuid.UUID, int] = defaultdict(int)
    for task in deduped_tasks:
        if task.project_id is not None and task.project_id in active_project_ids:
            proj_tasks_total[task.project_id] += 1
            if task.status == TaskStatus.DONE.value:
                proj_tasks_done[task.project_id] += 1

    linked_projects = [
        GoalLinkedProjectOut(
            id=p.id,
            name=p.name,
            area_id=p.area_id,
            area_name=p.area.name if p.area else None,
            area_slug=p.area.slug if p.area else None,
            status="archived" if p.is_archived else "active",
            tasks_total=proj_tasks_total.get(p.id, 0),
            tasks_done=proj_tasks_done.get(p.id, 0),
        )
        for p in projects
    ]
    linked_tasks = [to_task_out(t) for t in deduped_tasks]

    habits = db.scalars(
        select(Habit)
        .options(joinedload(Habit.area), joinedload(Habit.goal), joinedload(Habit.linked_project))
        .where(Habit.goal_id == goal.id, Habit.status != HabitStatus.ARCHIVED.value)
        .order_by(Habit.sort_order.asc(), Habit.created_at.asc())
    ).all()
    habits_out = build_habits_out(db, habits)
    linked_habits = [
        GoalLinkedHabitOut(
            id=h.id,
            title=h.title,
            status=h.status.value,
            frequency_type=h.cadence_type.value,
            current_streak=h.current_streak,
        )
        for h in habits_out
    ]

    leisure_items = db.scalars(
        select(LeisureItem)
        .where(LeisureItem.goal_id == goal.id)
        .order_by(LeisureItem.created_at.desc())
    ).all()
    linked_leisure_items = [
        GoalLinkedLeisureOut(
            id=item.id,
            title=item.title,
            category=item.category,
            status=item.status,
            creator=item.creator,
            rating=item.rating,
        )
        for item in leisure_items
    ]

    return GoalDetailOut(
        **goal_out.model_dump(),
        linked_projects=linked_projects,
        linked_tasks=linked_tasks,
        linked_habits=linked_habits,
        linked_leisure_items=linked_leisure_items,
    )


def enforce_domino_uniqueness(
    db: Session, annual_plan_id: uuid.UUID, domino_goal_id: uuid.UUID
) -> None:
    """Ensure only one goal per annual plan has is_domino=True."""
    db.execute(
        update(Goal)
        .where(
            Goal.annual_plan_id == annual_plan_id,
            Goal.id != domino_goal_id,
            Goal.is_domino.is_(True),
        )
        .values(is_domino=False)
    )


def sync_smart_action_tasks_on_goal_update(
    db: Session,
    old_actions: list[dict],
    new_actions: list[SmartActionItem],
) -> list[dict]:
    """Normalize timestamps on smart_actions and sync linked Tasks when completed toggles."""
    from datetime import UTC, datetime

    now = datetime.now(UTC)
    old_by_id = {str(a.get("id")): a for a in (old_actions or [])}
    serialized: list[dict] = []

    for action in new_actions:
        prev = old_by_id.get(action.id)
        if action.created_at is None:
            if prev is not None and prev.get("created_at") is not None:
                prev_parsed = SmartActionItem.model_validate(prev)
                action = action.model_copy(update={"created_at": prev_parsed.created_at or now})
            else:
                action = action.model_copy(update={"created_at": now})

        prev_completed = bool(prev.get("completed", False)) if prev else None
        prev_text = prev.get("text") if prev else None
        if action.updated_at is None or (
            prev is not None and (prev_completed != action.completed or prev_text != action.text)
        ):
            action = action.model_copy(update={"updated_at": now})

        if action.linked_task_id is not None and (
            prev is None or prev_completed != action.completed
        ):
            task = db.get(Task, action.linked_task_id)
            if task is not None and task.status != TaskStatus.ARCHIVED.value:
                if action.completed and task.status != TaskStatus.DONE.value:
                    mark_task_done(db, task, sync_smart_actions=False)
                elif not action.completed and task.status == TaskStatus.DONE.value:
                    reopen_task(db, task, sync_smart_actions=False)

        serialized.append(action.model_dump(mode="json"))

    return serialized
