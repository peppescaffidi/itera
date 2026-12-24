from __future__ import annotations

from datetime import date

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.schemas.health import (
    HealthSettingsOut,
    HealthSettingsUpdate,
    HealthSleepNightOut,
    HealthSummaryOut,
    HealthSyncRequest,
    HealthSyncResponse,
    HealthWorkoutOut,
)
from app.services.health import (
    build_health_settings_out,
    build_health_summary,
    list_sleep_nights,
    list_workouts,
    sync_health_data,
    update_health_settings,
)

router = APIRouter(prefix="/health", tags=["health"])


@router.post("/sync", response_model=HealthSyncResponse)
def post_health_sync(
    payload: HealthSyncRequest,
    db: Session = Depends(get_db),
) -> HealthSyncResponse:
    return sync_health_data(db, payload)


@router.get("/summary", response_model=HealthSummaryOut)
def get_health_summary(
    days: int = Query(default=14, ge=1, le=90),
    db: Session = Depends(get_db),
) -> HealthSummaryOut:
    return build_health_summary(db, days=days)


@router.get("/sleep", response_model=list[HealthSleepNightOut])
def get_health_sleep(
    start_date: date | None = Query(default=None),
    end_date: date | None = Query(default=None),
    db: Session = Depends(get_db),
) -> list[HealthSleepNightOut]:
    return list_sleep_nights(db, start_date=start_date, end_date=end_date)


@router.get("/workouts", response_model=list[HealthWorkoutOut])
def get_health_workouts(
    start_date: date | None = Query(default=None),
    end_date: date | None = Query(default=None),
    counted_only: bool = Query(default=False),
    db: Session = Depends(get_db),
) -> list[HealthWorkoutOut]:
    return list_workouts(db, start_date=start_date, end_date=end_date, counted_only=counted_only)


@router.get("/settings", response_model=HealthSettingsOut)
def get_health_settings_endpoint(
    db: Session = Depends(get_db),
) -> HealthSettingsOut:
    return build_health_settings_out(db)


@router.patch("/settings", response_model=HealthSettingsOut)
def patch_health_settings_endpoint(
    payload: HealthSettingsUpdate,
    db: Session = Depends(get_db),
) -> HealthSettingsOut:
    update_health_settings(
        db,
        enabled=payload.enabled,
        min_workout_minutes=payload.min_workout_minutes,
        excluded_workout_types=payload.excluded_workout_types,
        auto_complete_linked_tasks=payload.auto_complete_linked_tasks,
        backfill_days=payload.backfill_days,
    )
    return build_health_settings_out(db)
