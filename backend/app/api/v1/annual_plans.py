from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from app.core.database import get_db
from app.models.annual_plan import DEFAULT_RETROSPECTIVE, AnnualPlan, Quarter
from app.models.goal import Goal
from app.schemas.annual_plan import AnnualPlanOut, AnnualPlanUpdate, QuarterOut, QuarterUpdate
from app.services.goals import build_goals_out, get_or_create_annual_plan

router = APIRouter(prefix="/annual-plans", tags=["annual-plans"])


def _build_annual_plan_out(db: Session, plan: AnnualPlan) -> AnnualPlanOut:
    quarters = db.scalars(
        select(Quarter)
        .where(Quarter.annual_plan_id == plan.id)
        .order_by(Quarter.quarter_number.asc())
    ).all()
    goals = db.scalars(
        select(Goal)
        .options(joinedload(Goal.quarter), joinedload(Goal.area))
        .where(Goal.annual_plan_id == plan.id)
        .order_by(Goal.priority_order.asc(), Goal.created_at.asc())
    ).all()

    retro = {**DEFAULT_RETROSPECTIVE, **(plan.retrospective or {})}
    return AnnualPlanOut(
        id=plan.id,
        year=plan.year,
        vision_3_5y=plan.vision_3_5y,
        retrospective=retro,
        money_no_object=plan.money_no_object,
        principles=plan.principles,
        mission=plan.mission,
        year_title=plan.year_title,
        quarters=[QuarterOut.model_validate(q) for q in quarters],
        goals=build_goals_out(db, goals),
        created_at=plan.created_at,
        updated_at=plan.updated_at,
    )


@router.get("/{year}", response_model=AnnualPlanOut)
def get_annual_plan(year: int, db: Session = Depends(get_db)) -> AnnualPlanOut:
    """Get or idempotently create the annual plan for the given year."""
    plan = get_or_create_annual_plan(db, year)
    return _build_annual_plan_out(db, plan)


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

    db.commit()
    db.refresh(plan)
    return _build_annual_plan_out(db, plan)


@router.put("/{year}/quarters/{quarter_number}", response_model=QuarterOut)
def update_quarter(
    year: int,
    quarter_number: int,
    payload: QuarterUpdate,
    db: Session = Depends(get_db),
) -> QuarterOut:
    """Update theme and notes for a quarter (1..4)."""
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

    db.commit()
    db.refresh(quarter)
    return QuarterOut.model_validate(quarter)
