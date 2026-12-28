from __future__ import annotations

from datetime import UTC, datetime
from typing import Any, Literal

from mcp.server.mcpserver.exceptions import ToolError
from pydantic import ValidationError
from sqlalchemy import select

from app.api.v1.weekly_reviews import (
    _monday_of_week,
    _to_weekly_review_out,
)
from app.api.v1.weekly_reviews import (
    get_weekly_review_snapshot as api_get_weekly_review_snapshot,
)
from app.mcp.context import current_mcp_principal
from app.mcp.helpers import (
    check_write_access,
    get_db_session,
    parse_date,
    require_uuid,
    today_for_user,
    validate_clear_fields,
)
from app.mcp.instance import mcp_server
from app.models.weekly_review import WeeklyReview, default_checklist_state
from app.schemas.weekly_review import WeeklyGoalItem, WeeklyGoalPatch


def _validate_not_future_week(db: Any, week_start: Any) -> None:
    """Reject weekly review creation/lookup for ISO weeks strictly in the future."""
    if week_start > _monday_of_week(today_for_user(db)):
        raise ToolError("Cannot create a weekly review for a future week")


def _apply_single_goal_patch(
    raw_goals: list[dict[str, Any]] | None,
    goal_id: str,
    patch: WeeklyGoalPatch,
) -> list[dict[str, Any]]:
    """Apply a validated WeeklyGoalPatch to a single goal item by id."""
    fields_set = patch.model_fields_set
    updated_goals: list[dict[str, Any]] = []
    found = False
    for raw_goal in raw_goals or []:
        goal_dict = dict(raw_goal)
        if goal_dict.get("id") == goal_id:
            found = True
            if "completed" in fields_set and patch.completed is not None:
                goal_dict["completed"] = patch.completed
            if "notes" in fields_set:
                goal_dict["notes"] = patch.notes
        updated_goals.append(goal_dict)
    if not found:
        raise ToolError(f"Weekly goal not found: {goal_id}")
    return updated_goals


@mcp_server.tool()
def get_weekly_review(
    action: Literal["current", "list", "get", "snapshot"] = "current",
    review_id: str | None = None,
    reference_date: str | None = None,
    limit: int = 20,
) -> dict[str, Any] | list[dict[str, Any]]:
    """Read Weekly Reviews or the live Weekly Review snapshot (overdue, inbox, week tasks,
    unscheduled tasks, waiting/someday, annual goals, habit summary, previous week goals).
    - action='current': get (or create if writable) the review for the current/reference ISO week.
    - action='list': list weekly reviews ordered newest first.
    - action='get': read a single review by review_id.
    - action='snapshot': return live aggregated snapshot for review_id (or current week if omitted).
    """
    with get_db_session() as db:
        if action == "list":
            clamped = max(1, min(limit, 52))
            reviews = db.scalars(
                select(WeeklyReview).order_by(WeeklyReview.week_start_date.desc()).limit(clamped)
            ).all()
            return [_to_weekly_review_out(r).model_dump(mode="json") for r in reviews]

        if action == "get":
            rid = require_uuid(review_id, "review_id")
            review = db.get(WeeklyReview, rid)
            if review is None:
                raise ToolError(f"WeeklyReview not found: {review_id}")
            return _to_weekly_review_out(review).model_dump(mode="json")

        if action == "current":
            ref = parse_date(reference_date, "reference_date") or today_for_user(db)
            week_start = _monday_of_week(ref)
            _validate_not_future_week(db, week_start)
            review = db.scalar(
                select(WeeklyReview).where(WeeklyReview.week_start_date == week_start)
            )
            if review is None:
                principal = current_mcp_principal.get()
                if principal is not None and not principal.can_write:
                    return {
                        "exists": False,
                        "week_start_date": week_start.isoformat(),
                        "status": "not_started",
                        "checklist_state": default_checklist_state(),
                        "weekly_goals": [],
                    }
                review = WeeklyReview(
                    week_start_date=week_start,
                    status="in_progress",
                    checklist_state=default_checklist_state(),
                    weekly_goals=[],
                )
                db.add(review)
                db.commit()
                db.refresh(review)
            return _to_weekly_review_out(review).model_dump(mode="json")

        # action == "snapshot"
        if review_id is not None:
            rid = require_uuid(review_id, "review_id")
            review = db.get(WeeklyReview, rid)
            if review is None:
                raise ToolError(f"WeeklyReview not found: {review_id}")
        else:
            ref = parse_date(reference_date, "reference_date") or today_for_user(db)
            week_start = _monday_of_week(ref)
            _validate_not_future_week(db, week_start)
            review = db.scalar(
                select(WeeklyReview).where(WeeklyReview.week_start_date == week_start)
            )
            if review is None:
                check_write_access()
                review = WeeklyReview(
                    week_start_date=week_start,
                    status="in_progress",
                    checklist_state=default_checklist_state(),
                    weekly_goals=[],
                )
                db.add(review)
                db.commit()
                db.refresh(review)

        return api_get_weekly_review_snapshot(review.id, db=db).model_dump(mode="json")


@mcp_server.tool()
def update_weekly_review(
    review_id: str,
    checklist_state: dict[str, bool] | None = None,
    went_well: str | None = None,
    stop_doing: str | None = None,
    start_doing: str | None = None,
    weekly_goals: list[dict[str, Any]] | None = None,
    goal_id: str | None = None,
    goal_completed: bool | None = None,
    goal_notes: str | None = None,
    complete: bool = False,
    clear_fields: list[str] | None = None,
) -> dict[str, Any]:
    """Update a Weekly Review's checklist (merged), retrospective reflections (went_well,
    stop_doing, start_doing), and weekly_goals ([{id, text, completed, notes?}]).
    For targeted single-goal updates without resending all weekly_goals, pass goal_id with
    goal_completed and/or goal_notes (or clear_fields=['goal_notes'] to clear notes).
    Set complete=True to mark the weekly review as completed.
    """
    check_write_access()
    rid = require_uuid(review_id, "review_id")
    to_clear = validate_clear_fields(
        clear_fields, {"went_well", "stop_doing", "start_doing", "goal_notes"}
    )

    if goal_id is not None and weekly_goals is not None:
        raise ToolError("Cannot combine weekly_goals and goal_id in the same update")
    if goal_id is None and (
        goal_completed is not None or goal_notes is not None or "goal_notes" in to_clear
    ):
        raise ToolError("goal_id is required when updating goal_completed or goal_notes")

    goal_patch: WeeklyGoalPatch | None = None
    if goal_id is not None:
        patch_kwargs: dict[str, Any] = {}
        if goal_completed is not None:
            patch_kwargs["completed"] = goal_completed
        if "goal_notes" in to_clear:
            patch_kwargs["notes"] = None
        elif goal_notes is not None:
            patch_kwargs["notes"] = goal_notes
        try:
            goal_patch = WeeklyGoalPatch(**patch_kwargs)
        except ValidationError as exc:
            raise ToolError(f"Invalid goal patch: {exc}") from exc

    with get_db_session() as db:
        review = db.get(WeeklyReview, rid)
        if review is None:
            raise ToolError(f"WeeklyReview not found: {review_id}")

        if checklist_state is not None:
            merged = {
                **default_checklist_state(),
                **(review.checklist_state or {}),
                **{str(k): bool(v) for k, v in checklist_state.items()},
            }
            review.checklist_state = merged

        for fname, val in (
            ("went_well", went_well),
            ("stop_doing", stop_doing),
            ("start_doing", start_doing),
        ):
            if fname in to_clear:
                setattr(review, fname, None)
            elif val is not None:
                setattr(review, fname, val)

        if weekly_goals is not None:
            try:
                validated_goals = [WeeklyGoalItem.model_validate(item) for item in weekly_goals]
            except ValidationError as exc:
                raise ToolError(f"Invalid weekly_goals: {exc}") from exc
            review.weekly_goals = [g.model_dump() for g in validated_goals]
        elif goal_id is not None and goal_patch is not None:
            review.weekly_goals = _apply_single_goal_patch(
                review.weekly_goals, goal_id, goal_patch
            )

        if complete:
            review.status = "completed"
            review.completed_at = review.completed_at or datetime.now(UTC)

        db.commit()
        db.refresh(review)
        return _to_weekly_review_out(review).model_dump(mode="json")
