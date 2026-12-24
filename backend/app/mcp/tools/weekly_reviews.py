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
from app.schemas.weekly_review import WeeklyGoalItem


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
    complete: bool = False,
    clear_fields: list[str] | None = None,
) -> dict[str, Any]:
    """Update a Weekly Review's checklist (merged), retrospective reflections (went_well,
    stop_doing, start_doing), and weekly_goals ([{id, text, completed}]). Set complete=True
    to mark the weekly review as completed.
    """
    check_write_access()
    rid = require_uuid(review_id, "review_id")
    to_clear = validate_clear_fields(clear_fields, {"went_well", "stop_doing", "start_doing"})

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

        if complete:
            review.status = "completed"
            review.completed_at = datetime.now(UTC)

        db.commit()
        db.refresh(review)
        return _to_weekly_review_out(review).model_dump(mode="json")
