import uuid
from datetime import UTC, date, datetime, time, timedelta
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Body, Depends, HTTPException
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, joinedload

from app.api.v1.tasks import _to_task_out
from app.core.config import settings
from app.core.database import get_db
from app.models.annual_plan import AnnualPlan
from app.models.area import Area
from app.models.goal import Goal
from app.models.task import Task, TaskStatus
from app.models.weekly_review import WeeklyReview, default_checklist_state
from app.schemas.weekly_review import (
    WeeklyGoalItem,
    WeeklyGoalPatch,
    WeeklyReviewCurrentRequest,
    WeeklyReviewOut,
    WeeklyReviewSnapshotOut,
    WeeklyReviewUpdate,
)
from app.services.annual_plans import build_active_quarter_focus
from app.services.goals import build_goals_out
from app.services.habits import build_weekly_habit_summary

router = APIRouter(prefix="/weekly-reviews", tags=["weekly-reviews"])

_ACTIVE_OPEN_STATUSES = (TaskStatus.INBOX.value, TaskStatus.ACTIVE.value)


def _today_local() -> date:
    return datetime.now(ZoneInfo(settings.app_timezone)).date()


def _monday_of_week(ref: date) -> date:
    return ref - timedelta(days=ref.weekday())


def _week_utc_bounds(week_start_date: date) -> tuple[datetime, datetime]:
    """Return [start, end) UTC datetimes for an ISO week in app_timezone."""
    tz = ZoneInfo(settings.app_timezone)
    start_local = datetime.combine(week_start_date, time.min, tzinfo=tz)
    end_local = datetime.combine(week_start_date + timedelta(days=7), time.min, tzinfo=tz)
    return start_local.astimezone(UTC), end_local.astimezone(UTC)


def _to_weekly_review_out(review: WeeklyReview) -> WeeklyReviewOut:
    checklist = {**default_checklist_state(), **(review.checklist_state or {})}
    goals = [WeeklyGoalItem.model_validate(item) for item in (review.weekly_goals or [])]
    return WeeklyReviewOut(
        id=review.id,
        week_start_date=review.week_start_date,
        status=review.status,
        checklist_state=checklist,
        went_well=review.went_well,
        stop_doing=review.stop_doing,
        start_doing=review.start_doing,
        weekly_goals=goals,
        ai_summary=review.ai_summary,
        completed_at=review.completed_at,
        created_at=review.created_at,
        updated_at=review.updated_at,
    )


@router.post("/current", response_model=WeeklyReviewOut)
def get_or_create_current_weekly_review(
    payload: WeeklyReviewCurrentRequest | None = Body(default=None),
    db: Session = Depends(get_db),
) -> WeeklyReviewOut:
    """Get or create the WeeklyReview for the current (or reference_date) ISO week."""
    today = _today_local()
    ref = payload.reference_date if payload and payload.reference_date else today
    week_start = _monday_of_week(ref)
    if week_start > _monday_of_week(today):
        raise HTTPException(
            status_code=422,
            detail="Cannot create a weekly review for a future week",
        )

    review = db.scalar(select(WeeklyReview).where(WeeklyReview.week_start_date == week_start))
    if review is None:
        review = WeeklyReview(
            week_start_date=week_start,
            status="in_progress",
            checklist_state=default_checklist_state(),
            weekly_goals=[],
        )
        db.add(review)
        try:
            db.commit()
            db.refresh(review)
        except IntegrityError as exc:
            db.rollback()
            review = db.scalar(
                select(WeeklyReview).where(WeeklyReview.week_start_date == week_start)
            )
            if review is None:
                raise HTTPException(
                    status_code=500,
                    detail="Failed to create or retrieve weekly review",
                ) from exc

    return _to_weekly_review_out(review)


@router.get("", response_model=list[WeeklyReviewOut])
def list_weekly_reviews(db: Session = Depends(get_db)) -> list[WeeklyReviewOut]:
    """List all weekly reviews ordered by week_start_date descending."""
    reviews = db.scalars(select(WeeklyReview).order_by(WeeklyReview.week_start_date.desc())).all()
    return [_to_weekly_review_out(r) for r in reviews]


@router.get("/{review_id}", response_model=WeeklyReviewOut)
def get_weekly_review(review_id: uuid.UUID, db: Session = Depends(get_db)) -> WeeklyReviewOut:
    """Get a single weekly review by ID."""
    review = db.get(WeeklyReview, review_id)
    if review is None:
        raise HTTPException(status_code=404, detail="WeeklyReview not found")
    return _to_weekly_review_out(review)


@router.get("/{review_id}/snapshot", response_model=WeeklyReviewSnapshotOut)
def get_weekly_review_snapshot(
    review_id: uuid.UUID, db: Session = Depends(get_db)
) -> WeeklyReviewSnapshotOut:
    """Return live GTD datasets, annual goals, and weekly stats for the review wizard."""
    review = db.get(WeeklyReview, review_id)
    if review is None:
        raise HTTPException(status_code=404, detail="WeeklyReview not found")

    today = _today_local()
    week_end = today + timedelta(days=7)

    tasks = db.scalars(
        select(Task)
        .options(joinedload(Task.area), joinedload(Task.project), joinedload(Task.goal))
        .where(Task.status != TaskStatus.ARCHIVED.value)
        .order_by(Task.priority.asc(), Task.due_date.asc().nulls_last(), Task.created_at.desc())
    ).all()

    overdue_tasks = []
    inbox_tasks = []
    today_tasks = []
    week_tasks = []
    unscheduled_home_tasks = []
    unscheduled_project_tasks = []
    waiting_for_tasks = []
    someday_maybe_tasks = []

    home_area = db.scalar(select(Area).where(Area.slug == "home"))
    home_area_id = home_area.id if home_area else None

    for task in tasks:
        if task.status == TaskStatus.INBOX.value:
            inbox_tasks.append(_to_task_out(task))

        if task.status in _ACTIVE_OPEN_STATUSES and task.due_date is not None:
            if task.due_date < today:
                overdue_tasks.append(_to_task_out(task))
            if task.due_date == today:
                today_tasks.append(_to_task_out(task))
            if today <= task.due_date <= week_end:
                week_tasks.append(_to_task_out(task))

        if task.status == TaskStatus.ACTIVE.value and task.due_date is None:
            if home_area_id is not None and task.area_id == home_area_id:
                unscheduled_home_tasks.append(_to_task_out(task))
            else:
                unscheduled_project_tasks.append(_to_task_out(task))

        if task.status == TaskStatus.WAITING_FOR.value:
            waiting_for_tasks.append(_to_task_out(task))
        elif task.status == TaskStatus.SOMEDAY_MAYBE.value:
            someday_maybe_tasks.append(_to_task_out(task))

    # Annual goals for review.week_start_date.year
    goals = db.scalars(
        select(Goal)
        .join(AnnualPlan)
        .options(joinedload(Goal.quarter), joinedload(Goal.area))
        .where(AnnualPlan.year == review.week_start_date.year)
        .order_by(Goal.priority_order.asc(), Goal.created_at.asc())
    ).all()
    annual_goals = build_goals_out(db, goals)

    week_start_dt, week_end_dt = _week_utc_bounds(review.week_start_date)
    completed_this_week_count = (
        db.scalar(
            select(func.count(Task.id)).where(
                Task.status == TaskStatus.DONE.value,
                Task.completed_at.is_not(None),
                Task.completed_at >= week_start_dt,
                Task.completed_at < week_end_dt,
            )
        )
        or 0
    )

    prev_review = db.scalar(
        select(WeeklyReview)
        .where(WeeklyReview.week_start_date < review.week_start_date)
        .order_by(WeeklyReview.week_start_date.desc())
        .limit(1)
    )
    previous_week_goals = (
        [WeeklyGoalItem.model_validate(item) for item in (prev_review.weekly_goals or [])]
        if prev_review is not None
        else []
    )

    habit_summary = build_weekly_habit_summary(
        db,
        review.week_start_date,
        reference_date=today,
    )
    active_quarter_focus = build_active_quarter_focus(db, review.week_start_date)

    return WeeklyReviewSnapshotOut(
        review_id=review.id,
        week_start_date=review.week_start_date,
        overdue_tasks=overdue_tasks,
        inbox_tasks=inbox_tasks,
        today_tasks=today_tasks,
        week_tasks=week_tasks,
        unscheduled_home_tasks=unscheduled_home_tasks,
        unscheduled_project_tasks=unscheduled_project_tasks,
        waiting_for_tasks=waiting_for_tasks,
        someday_maybe_tasks=someday_maybe_tasks,
        annual_goals=annual_goals,
        completed_this_week_count=completed_this_week_count,
        previous_week_goals=previous_week_goals,
        previous_week_review_id=prev_review.id if prev_review is not None else None,
        previous_week_start_date=prev_review.week_start_date if prev_review is not None else None,
        is_past_week=review.week_start_date < _monday_of_week(today),
        habit_summary=habit_summary,
        active_quarter_focus=active_quarter_focus,
    )


@router.patch("/{review_id}", response_model=WeeklyReviewOut)
def update_weekly_review(
    review_id: uuid.UUID, payload: WeeklyReviewUpdate, db: Session = Depends(get_db)
) -> WeeklyReviewOut:
    """Partially update a weekly review (merging checklist_state keys)."""
    review = db.get(WeeklyReview, review_id)
    if review is None:
        raise HTTPException(status_code=404, detail="WeeklyReview not found")

    fields_set = payload.model_fields_set

    if "checklist_state" in fields_set and payload.checklist_state is not None:
        merged = {
            **default_checklist_state(),
            **(review.checklist_state or {}),
            **payload.checklist_state,
        }
        review.checklist_state = merged
    if "went_well" in fields_set:
        review.went_well = payload.went_well
    if "stop_doing" in fields_set:
        review.stop_doing = payload.stop_doing
    if "start_doing" in fields_set:
        review.start_doing = payload.start_doing
    if "weekly_goals" in fields_set and payload.weekly_goals is not None:
        review.weekly_goals = [g.model_dump() for g in payload.weekly_goals]

    db.commit()
    db.refresh(review)
    return _to_weekly_review_out(review)


@router.patch("/{review_id}/goals/{goal_id}", response_model=WeeklyReviewOut)
def update_weekly_review_goal(
    review_id: uuid.UUID,
    goal_id: str,
    payload: WeeklyGoalPatch,
    db: Session = Depends(get_db),
) -> WeeklyReviewOut:
    """Partially update a single goal item inside a weekly review."""
    review = db.get(WeeklyReview, review_id)
    if review is None:
        raise HTTPException(status_code=404, detail="WeeklyReview not found")

    fields_set = payload.model_fields_set
    updated_goals: list[dict] = []
    found = False

    for raw_goal in review.weekly_goals or []:
        goal_dict = dict(raw_goal)
        if goal_dict.get("id") == goal_id:
            found = True
            if "completed" in fields_set and payload.completed is not None:
                goal_dict["completed"] = payload.completed
            if "notes" in fields_set:
                goal_dict["notes"] = payload.notes
        updated_goals.append(goal_dict)

    if not found:
        raise HTTPException(status_code=404, detail="Weekly goal not found")

    review.weekly_goals = updated_goals
    db.commit()
    db.refresh(review)
    return _to_weekly_review_out(review)


@router.post("/{review_id}/complete", response_model=WeeklyReviewOut)
def complete_weekly_review(review_id: uuid.UUID, db: Session = Depends(get_db)) -> WeeklyReviewOut:
    """Mark a weekly review as completed."""
    review = db.get(WeeklyReview, review_id)
    if review is None:
        raise HTTPException(status_code=404, detail="WeeklyReview not found")

    review.status = "completed"
    review.completed_at = review.completed_at or datetime.now(UTC)
    db.commit()
    db.refresh(review)
    return _to_weekly_review_out(review)
