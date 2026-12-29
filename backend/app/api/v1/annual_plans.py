from datetime import UTC, datetime

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import PlainTextResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.models.annual_plan import DEFAULT_RETROSPECTIVE, Quarter
from app.models.goal import Goal
from app.schemas.annual_plan import (
    AnnualPlanOut,
    AnnualPlanUpdate,
    OnePagerOut,
    QuarterlyReviewUpdateRequest,
    QuarterOut,
    QuarterUpdate,
)
from app.services.annual_plans import (
    build_annual_plan_one_pager,
    build_annual_plan_out,
    build_quarter_out,
)
from app.services.goals import get_or_create_annual_plan

router = APIRouter(prefix="/annual-plans", tags=["annual-plans"])
_build_annual_plan_out = build_annual_plan_out


@router.get("/{year}", response_model=AnnualPlanOut)
def get_annual_plan(year: int, db: Session = Depends(get_db)) -> AnnualPlanOut:
    """Get or idempotently create the annual plan for the given year."""
    plan = get_or_create_annual_plan(db, year)
    return build_annual_plan_out(db, plan)


@router.put("/{year}", response_model=AnnualPlanOut)
def update_annual_plan(
    year: int, payload: AnnualPlanUpdate, db: Session = Depends(get_db)
) -> AnnualPlanOut:
    """Partially update an annual plan, merging retrospective keys."""
    plan = get_or_create_annual_plan(db, year)
    fields_set = payload.model_fields_set

    if "vision_3_5y" in fields_set:
        plan.vision_3_5y = payload.vision_3_5y
    if "money_no_object" in fields_set:
        plan.money_no_object = payload.money_no_object
    if "principles" in fields_set:
        plan.principles = payload.principles
    if "mission" in fields_set:
        plan.mission = payload.mission
    if "year_title" in fields_set:
        plan.year_title = payload.year_title
    if "retrospective" in fields_set and payload.retrospective is not None:
        merged = {**DEFAULT_RETROSPECTIVE, **(plan.retrospective or {}), **payload.retrospective}
        plan.retrospective = merged
    if "wishes" in fields_set and payload.wishes is not None:
        plan.wishes = [w.model_dump(mode="json") for w in payload.wishes]
    if "retrospective_areas" in fields_set and payload.retrospective_areas is not None:
        plan.retrospective_areas = {
            k: v.model_dump(mode="json") for k, v in payload.retrospective_areas.items()
        }
    if "top_lessons" in fields_set and payload.top_lessons is not None:
        plan.top_lessons = list(payload.top_lessons)
    if "obstacles" in fields_set and payload.obstacles is not None:
        plan.obstacles = [o.model_dump(mode="json") for o in payload.obstacles]
    if "anti_failure_rule" in fields_set:
        plan.anti_failure_rule = (
            payload.anti_failure_rule.model_dump(mode="json")
            if payload.anti_failure_rule is not None
            else None
        )
    if "principles_list" in fields_set and payload.principles_list is not None:
        plan.principles_list = list(payload.principles_list)
    if "non_negotiables" in fields_set and payload.non_negotiables is not None:
        plan.non_negotiables = [
            nn.model_dump(mode="json", exclude={"habit_summary"})
            for nn in payload.non_negotiables
        ]
    if "guidelines" in fields_set and payload.guidelines is not None:
        plan.guidelines = payload.guidelines.model_dump(mode="json")

    db.commit()
    db.refresh(plan)
    return build_annual_plan_out(db, plan)


@router.get("/{year}/one-pager", response_model=OnePagerOut)
def get_annual_plan_one_pager(
    year: int,
    format: str | None = Query(default=None),
    db: Session = Depends(get_db),
) -> OnePagerOut | PlainTextResponse:
    """Return the Passo 6 'Il mio anno su una pagina' payload or markdown."""
    one_pager = build_annual_plan_one_pager(db, year)
    if format == "markdown":
        return PlainTextResponse(content=one_pager.markdown, media_type="text/markdown")
    return one_pager


@router.put("/{year}/quarters/{quarter_number}", response_model=QuarterOut)
def update_quarter(
    year: int,
    quarter_number: int,
    payload: QuarterUpdate,
    db: Session = Depends(get_db),
) -> QuarterOut:
    """Update theme, notes, primary_goal_id, micro_goals, budget, and review_date for Q1..Q4."""
    if quarter_number < 1 or quarter_number > 4:
        raise HTTPException(status_code=422, detail="quarter_number must be between 1 and 4")

    plan = get_or_create_annual_plan(db, year)
    quarter = db.scalar(
        select(Quarter).where(
            Quarter.annual_plan_id == plan.id, Quarter.quarter_number == quarter_number
        )
    )
    if quarter is None:
        raise HTTPException(status_code=404, detail="Quarter not found")

    fields_set = payload.model_fields_set
    if "theme" in fields_set:
        quarter.theme = payload.theme
    if "notes" in fields_set:
        quarter.notes = payload.notes
    if "primary_goal_id" in fields_set:
        if payload.primary_goal_id is not None:
            goal = db.get(Goal, payload.primary_goal_id)
            if goal is None or goal.annual_plan_id != plan.id:
                raise HTTPException(status_code=404, detail="Primary goal not found in plan")
        quarter.primary_goal_id = payload.primary_goal_id
    if "micro_goals" in fields_set and payload.micro_goals is not None:
        quarter.micro_goals = [m.model_dump(mode="json") for m in payload.micro_goals]
    if "weekly_hours_budget" in fields_set:
        quarter.weekly_hours_budget = payload.weekly_hours_budget
    if "review_date" in fields_set:
        quarter.review_date = payload.review_date

    db.commit()
    db.refresh(quarter)
    goals = db.scalars(select(Goal).where(Goal.annual_plan_id == plan.id)).all()
    return build_quarter_out(quarter, goals)


@router.put("/{year}/quarters/{quarter_number}/review", response_model=QuarterOut)
def update_quarterly_review(
    year: int,
    quarter_number: int,
    payload: QuarterlyReviewUpdateRequest,
    db: Session = Depends(get_db),
) -> QuarterOut:
    """Save or complete the 90-minute quarterly review, optionally applying goal moves."""
    if quarter_number < 1 or quarter_number > 4:
        raise HTTPException(status_code=422, detail="quarter_number must be between 1 and 4")

    plan = get_or_create_annual_plan(db, year)
    quarters = db.scalars(
        select(Quarter).where(Quarter.annual_plan_id == plan.id)
    ).all()
    quarter = next((q for q in quarters if q.quarter_number == quarter_number), None)
    if quarter is None:
        raise HTTPException(status_code=404, detail="Quarter not found")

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
    return build_quarter_out(quarter, goals)
