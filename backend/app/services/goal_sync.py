from __future__ import annotations

import uuid
from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.goal import Goal
from app.models.task import Task, TaskStatus


def sync_goal_smart_actions_for_task(db: Session, task: Task) -> None:
    """Sync Goal.smart_actions[].completed when a linked Task transitions to/from done."""
    task_id_str = str(task.id)
    is_done = task.status == TaskStatus.DONE.value
    now_iso = datetime.now(UTC).isoformat()

    goals = db.scalars(select(Goal).where(Goal.user_id == task.user_id)).all()
    for goal in goals:
        raw_actions = goal.smart_actions or []
        changed = False
        updated_actions: list[dict] = []
        for item in raw_actions:
            action = dict(item)
            if (
                str(action.get("linked_task_id") or "") == task_id_str
                and bool(action.get("completed", False)) != is_done
            ):
                action["completed"] = is_done
                action["updated_at"] = now_iso
                changed = True
            updated_actions.append(action)
        if changed:
            goal.smart_actions = updated_actions


def clear_smart_action_links_for_task(
    db: Session, task_id: uuid.UUID, user_id: uuid.UUID | None = None
) -> None:
    """Clear linked_task_id on any Goal.smart_actions referencing a deleted task."""
    task_id_str = str(task_id)
    now_iso = datetime.now(UTC).isoformat()

    stmt = select(Goal)
    if user_id is not None:
        stmt = stmt.where(Goal.user_id == user_id)

    goals = db.scalars(stmt).all()
    for goal in goals:
        raw_actions = goal.smart_actions or []
        changed = False
        updated_actions: list[dict] = []
        for item in raw_actions:
            action = dict(item)
            if str(action.get("linked_task_id") or "") == task_id_str:
                action["linked_task_id"] = None
                action["updated_at"] = now_iso
                changed = True
            updated_actions.append(action)
        if changed:
            goal.smart_actions = updated_actions
