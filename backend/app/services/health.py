from __future__ import annotations

import uuid
from datetime import UTC, date, datetime, timedelta
from typing import Any

from sqlalchemy import delete, select
from sqlalchemy.orm import Session, joinedload

from app.models.habit import (
    Habit,
    HabitDirection,
    HabitLog,
    HabitLogSource,
    HabitMetricType,
    HabitStatus,
)
from app.models.health import HealthSleepNight, HealthWorkout
from app.services.user_settings import get_user_setting, set_user_setting
from app.models.task import Task, TaskStatus
from app.schemas.habit import HabitLogCreate
from app.schemas.health import (
    HealthSettingsOut,
    HealthSleepNightOut,
    HealthSummaryOut,
    HealthSyncRequest,
    HealthSyncResponse,
    HealthWorkoutOut,
)
from app.services.habits import (
    _MINUTE_UNITS,
    ancestor_project_ids,
    today_local,
    upsert_habit_log,
)
from app.services.task_completion import mark_task_done

HEALTH_SETTINGS_KEY = "health_settings"
HEALTH_SYNC_STATE_KEY = "health_sync_state"

DEFAULT_MIN_WORKOUT_MINUTES = 15
DEFAULT_EXCLUDED_WORKOUT_TYPES = ["walking"]
DEFAULT_BACKFILL_DAYS = 14

_WORKOUT_KEYWORDS: dict[str, tuple[str, ...]] = {
    "running": ("corsa", "run", "running", "jogging", "correre"),
    "strength": ("palestra", "pesi", "forza", "gym", "strength", "allenamento", "workout"),
    "traditional_strength_training": (
        "palestra",
        "pesi",
        "forza",
        "gym",
        "strength",
        "allenamento",
        "workout",
    ),
    "functional_strength_training": (
        "palestra",
        "pesi",
        "forza",
        "gym",
        "strength",
        "allenamento",
        "workout",
    ),
    "cycling": ("bici", "ciclismo", "cycling", "bike", "spinning", "bicicletta"),
    "swimming": ("nuoto", "piscina", "swim", "swimming"),
    "yoga": ("yoga",),
    "pilates": ("pilates",),
    "padel": ("padel",),
    "tennis": ("tennis",),
    "hiit": ("hiit", "circuito", "crossfit"),
    "high_intensity_interval_training": ("hiit", "circuito", "crossfit"),
    "hiking": ("trekking", "escursione", "camminata", "hike", "hiking"),
    "football": ("calcio", "calcetto", "football", "soccer"),
    "soccer": ("calcio", "calcetto", "football", "soccer"),
    "core_training": ("core", "addominali"),
}


def _clamp_int(value: Any, low: int, high: int, default: int) -> int:
    try:
        num = int(value)
    except (TypeError, ValueError):
        return default
    return max(low, min(high, num))


def _load_setting_dict(db: Session, key: str) -> dict[str, Any]:
    return dict(get_user_setting(db, key) or {})


def _save_setting_dict(
    db: Session, key: str, value: dict[str, Any], *, commit: bool = True
) -> None:
    set_user_setting(db, key, value, commit=commit)


def _normalize_excluded_types(raw: Any) -> list[str]:
    if not isinstance(raw, list):
        return list(DEFAULT_EXCLUDED_WORKOUT_TYPES)
    seen: set[str] = set()
    normalized: list[str] = []
    for item in raw:
        val = str(item).strip().lower()
        if val and val not in seen:
            seen.add(val)
            normalized.append(val)
    return normalized


def _normalize_health_settings(raw: dict[str, Any]) -> dict[str, Any]:
    excluded = (
        _normalize_excluded_types(raw["excluded_workout_types"])
        if "excluded_workout_types" in raw
        else list(DEFAULT_EXCLUDED_WORKOUT_TYPES)
    )
    return {
        "enabled": bool(raw.get("enabled", True)),
        "min_workout_minutes": _clamp_int(
            raw.get("min_workout_minutes", DEFAULT_MIN_WORKOUT_MINUTES),
            1,
            180,
            DEFAULT_MIN_WORKOUT_MINUTES,
        ),
        "excluded_workout_types": excluded,
        "auto_complete_linked_tasks": bool(raw.get("auto_complete_linked_tasks", True)),
        "backfill_days": _clamp_int(
            raw.get("backfill_days", DEFAULT_BACKFILL_DAYS),
            1,
            90,
            DEFAULT_BACKFILL_DAYS,
        ),
    }


def get_health_settings(db: Session) -> dict[str, Any]:
    """Return normalized Apple Health sync settings from AppSetting."""
    return _normalize_health_settings(_load_setting_dict(db, HEALTH_SETTINGS_KEY))


def update_health_settings(
    db: Session,
    *,
    enabled: bool | None = None,
    min_workout_minutes: int | None = None,
    excluded_workout_types: list[str] | None = None,
    auto_complete_linked_tasks: bool | None = None,
    backfill_days: int | None = None,
) -> dict[str, Any]:
    """Update and clamp Apple Health sync settings."""
    current = get_health_settings(db)
    if enabled is not None:
        current["enabled"] = bool(enabled)
    if min_workout_minutes is not None:
        current["min_workout_minutes"] = _clamp_int(
            min_workout_minutes, 1, 180, DEFAULT_MIN_WORKOUT_MINUTES
        )
    if excluded_workout_types is not None:
        current["excluded_workout_types"] = _normalize_excluded_types(excluded_workout_types)
    if auto_complete_linked_tasks is not None:
        current["auto_complete_linked_tasks"] = bool(auto_complete_linked_tasks)
    if backfill_days is not None:
        current["backfill_days"] = _clamp_int(backfill_days, 1, 90, DEFAULT_BACKFILL_DAYS)
    _save_setting_dict(db, HEALTH_SETTINGS_KEY, current, commit=True)
    return current


def get_health_sync_state(db: Session) -> dict[str, Any]:
    """Return last Apple Health sync metadata from AppSetting."""
    raw = _load_setting_dict(db, HEALTH_SYNC_STATE_KEY)
    last_synced_raw = raw.get("last_synced_at")
    last_synced_at: datetime | None = None
    if isinstance(last_synced_raw, str) and last_synced_raw:
        try:
            last_synced_at = datetime.fromisoformat(last_synced_raw)
        except ValueError:
            last_synced_at = None
    return {
        "last_synced_at": last_synced_at,
        "last_device_name": raw.get("last_device_name"),
        "last_sleep_count": int(raw.get("last_sleep_count") or 0),
        "last_workout_count": int(raw.get("last_workout_count") or 0),
    }


def build_health_settings_out(db: Session) -> HealthSettingsOut:
    """Build combined HealthSettingsOut response."""
    cfg = get_health_settings(db)
    state = get_health_sync_state(db)
    return HealthSettingsOut(
        enabled=cfg["enabled"],
        min_workout_minutes=cfg["min_workout_minutes"],
        excluded_workout_types=cfg["excluded_workout_types"],
        auto_complete_linked_tasks=cfg["auto_complete_linked_tasks"],
        backfill_days=cfg["backfill_days"],
        last_synced_at=state["last_synced_at"],
        last_device_name=state["last_device_name"],
        last_sleep_count=state["last_sleep_count"],
        last_workout_count=state["last_workout_count"],
    )


def _habit_uses_minutes(habit: Habit) -> bool:
    return (
        habit.metric_type == HabitMetricType.QUANTITY.value
        and (habit.unit or "").strip().lower() in _MINUTE_UNITS
    )


def _sleep_value_for_habit(habit: Habit, total_sleep_minutes: float) -> float:
    if (habit.unit or "").strip().lower() in _MINUTE_UNITS:
        return round(total_sleep_minutes, 1)
    return round(total_sleep_minutes / 60.0, 2)


def _workout_value_for_habit(habit: Habit, duration_minutes: float) -> float:
    if habit.health_metric_key == "workout_minutes" or _habit_uses_minutes(habit):
        return round(duration_minutes, 1)
    return 1.0


def _score_task_for_workout(task: Task, activity_type: str, activity_name: str) -> int:
    title_lower = task.title.lower()
    keywords = set(_WORKOUT_KEYWORDS.get(activity_type, ()))
    for token in activity_name.lower().split():
        cleaned = token.strip(".,-_/()")
        if len(cleaned) >= 3:
            keywords.add(cleaned)
    return sum(1 for kw in keywords if kw in title_lower)


def _find_candidate_tasks_for_workout(
    db: Session,
    workout_date: date,
    matched_habits: list[Habit],
) -> list[Task]:
    matched_habit_ids = {h.id for h in matched_habits}
    matched_project_ids = {
        h.linked_project_id for h in matched_habits if h.linked_project_id is not None
    }
    if not matched_habit_ids and not matched_project_ids:
        return []

    already_matched_subq = select(HealthWorkout.matched_task_id).where(
        HealthWorkout.matched_task_id.is_not(None)
    )
    open_tasks = db.scalars(
        select(Task)
        .where(
            Task.status.notin_([TaskStatus.DONE.value, TaskStatus.ARCHIVED.value]),
            Task.due_date == workout_date,
            Task.id.notin_(already_matched_subq),
        )
        .order_by(Task.created_at.asc())
    ).all()

    candidates: list[Task] = []
    for task in open_tasks:
        if task.habit_id is not None and task.habit_id in matched_habit_ids:
            candidates.append(task)
            continue
        if task.project_id is not None and matched_project_ids:
            ancestors = ancestor_project_ids(db, task.project_id)
            if any(pid in matched_project_ids for pid in ancestors):
                candidates.append(task)
    return candidates


def _pick_best_task(
    candidates: list[Task],
    matched_habit_ids: set[uuid.UUID],
    activity_type: str,
    activity_name: str,
) -> Task:
    if len(candidates) == 1:
        return candidates[0]

    scored = [
        (_score_task_for_workout(t, activity_type, activity_name), t) for t in candidates
    ]
    max_score = max(score for score, _ in scored)
    if max_score > 0:
        top = [t for score, t in scored if score == max_score]
        for t in top:
            if t.habit_id in matched_habit_ids:
                return t
        return top[0]

    for t in candidates:
        if t.habit_id in matched_habit_ids:
            return t
    return candidates[0]


def sync_health_data(db: Session, payload: HealthSyncRequest) -> HealthSyncResponse:
    """Ingest Apple Health sleep nights and workouts idempotently with zero double-counting."""
    now = datetime.now(UTC)
    today = today_local()
    cfg = get_health_settings(db)

    if not cfg["enabled"]:
        return HealthSyncResponse(
            sleep_upserted=0,
            workouts_upserted=0,
            workouts_counted=0,
            workouts_excluded=0,
            habit_logs_upserted=0,
            tasks_completed=0,
            completed_task_ids=[],
            completed_task_titles=[],
            synced_at=now,
        )

    active_health_habits = db.scalars(
        select(Habit).where(
            Habit.status == HabitStatus.ACTIVE.value,
            Habit.health_metric_key.is_not(None),
        )
    ).all()
    sleep_habits = [h for h in active_health_habits if h.health_metric_key == "sleep_hours"]

    sleep_upserted = 0
    workouts_upserted = 0
    workouts_counted = 0
    workouts_excluded = 0
    habit_logs_upserted = 0
    tasks_completed = 0
    completed_task_ids: list[uuid.UUID] = []
    completed_task_titles: list[str] = []

    for item in payload.sleep_nights:
        ext_id = item.external_id or f"hk-sleep-{item.sleep_date.isoformat()}"
        night = db.scalar(
            select(HealthSleepNight).where(HealthSleepNight.sleep_date == item.sleep_date)
        )
        if night is None:
            night = HealthSleepNight(
                sleep_date=item.sleep_date,
                total_sleep_minutes=item.total_sleep_minutes,
                in_bed_minutes=item.in_bed_minutes,
                awake_minutes=item.awake_minutes,
                rem_minutes=item.rem_minutes,
                core_minutes=item.core_minutes,
                deep_minutes=item.deep_minutes,
                bedtime_at=item.bedtime_at,
                wake_at=item.wake_at,
                source_name=item.source_name,
                external_id=ext_id,
                synced_at=now,
            )
            db.add(night)
        else:
            night.total_sleep_minutes = item.total_sleep_minutes
            night.in_bed_minutes = item.in_bed_minutes
            night.awake_minutes = item.awake_minutes
            night.rem_minutes = item.rem_minutes
            night.core_minutes = item.core_minutes
            night.deep_minutes = item.deep_minutes
            night.bedtime_at = item.bedtime_at
            night.wake_at = item.wake_at
            night.source_name = item.source_name
            night.external_id = ext_id
            night.synced_at = now
        sleep_upserted += 1

        hours_str = f"{item.total_sleep_minutes / 60.0:.1f}h"
        for habit in sleep_habits:
            val = _sleep_value_for_habit(habit, item.total_sleep_minutes)
            upsert_habit_log(
                db,
                habit,
                HabitLogCreate(
                    log_date=item.sleep_date,
                    value=val,
                    mode="set",
                    source=HabitLogSource.APPLE_HEALTH,
                    external_id=f"hk-sleep-{item.sleep_date.isoformat()}",
                    note=f"Apple Health · {hours_str}",
                ),
                today=today,
            )
            habit_logs_upserted += 1

    excluded_set = set(cfg["excluded_workout_types"])
    min_minutes = cfg["min_workout_minutes"]

    for item in payload.workouts:
        activity_type = item.activity_type.strip().lower()
        counts = (item.duration_minutes >= min_minutes) and (activity_type not in excluded_set)

        workout = db.scalar(
            select(HealthWorkout).where(HealthWorkout.external_id == item.external_id)
        )
        if workout is None:
            workout = HealthWorkout(
                external_id=item.external_id,
                workout_date=item.workout_date,
                activity_type=activity_type,
                activity_name=item.activity_name,
                started_at=item.started_at,
                ended_at=item.ended_at,
                duration_minutes=item.duration_minutes,
                active_energy_kcal=item.active_energy_kcal,
                distance_meters=item.distance_meters,
                avg_heart_rate=item.avg_heart_rate,
                is_indoor=item.is_indoor,
                source_name=item.source_name,
                counts_for_habits=counts,
                synced_at=now,
            )
            db.add(workout)
        else:
            workout.workout_date = item.workout_date
            workout.activity_type = activity_type
            workout.activity_name = item.activity_name
            workout.started_at = item.started_at
            workout.ended_at = item.ended_at
            workout.duration_minutes = item.duration_minutes
            workout.active_energy_kcal = item.active_energy_kcal
            workout.distance_meters = item.distance_meters
            workout.avg_heart_rate = item.avg_heart_rate
            workout.is_indoor = item.is_indoor
            workout.source_name = item.source_name
            workout.counts_for_habits = counts
            workout.synced_at = now
        db.flush()
        workouts_upserted += 1
        if counts:
            workouts_counted += 1
        else:
            workouts_excluded += 1
            db.execute(
                delete(HabitLog).where(
                    HabitLog.source == HabitLogSource.APPLE_HEALTH.value,
                    HabitLog.external_id == f"hk-workout-{item.external_id}",
                )
            )
            continue

        allowed_keys = {
            "workout_count",
            "workout_minutes",
            "workouts",
            f"workout:{activity_type}",
        }
        matched_habits = [h for h in active_health_habits if h.health_metric_key in allowed_keys]
        if not matched_habits:
            continue

        matched_by_id = {h.id: h for h in matched_habits}
        covered_habit_ids: set[uuid.UUID] = set()

        if workout.matched_task_id is not None:
            existing_task_logs = db.scalars(
                select(HabitLog).where(HabitLog.task_id == workout.matched_task_id)
            ).all()
            for tlog in existing_task_logs:
                covered_habit_ids.add(tlog.habit_id)
                habit_obj = matched_by_id.get(tlog.habit_id)
                if habit_obj and (
                    habit_obj.health_metric_key == "workout_minutes"
                    or _habit_uses_minutes(habit_obj)
                ):
                    tlog.value = round(item.duration_minutes, 1)
        elif cfg["auto_complete_linked_tasks"]:
            candidates = _find_candidate_tasks_for_workout(db, item.workout_date, matched_habits)
            if candidates:
                chosen_task = _pick_best_task(
                    candidates, set(matched_by_id.keys()), activity_type, item.activity_name
                )
                mark_task_done(db, chosen_task, reference_date=item.workout_date)
                db.flush()
                workout.matched_task_id = chosen_task.id

                task_logs = db.scalars(
                    select(HabitLog).where(HabitLog.task_id == chosen_task.id)
                ).all()
                for tlog in task_logs:
                    covered_habit_ids.add(tlog.habit_id)
                    habit_obj = matched_by_id.get(tlog.habit_id)
                    if habit_obj and (
                        habit_obj.health_metric_key == "workout_minutes"
                        or _habit_uses_minutes(habit_obj)
                    ):
                        tlog.value = round(item.duration_minutes, 1)

                tasks_completed += 1
                completed_task_ids.append(chosen_task.id)
                completed_task_titles.append(chosen_task.title)

        if covered_habit_ids:
            db.execute(
                delete(HabitLog).where(
                    HabitLog.habit_id.in_(covered_habit_ids),
                    HabitLog.source == HabitLogSource.APPLE_HEALTH.value,
                    HabitLog.external_id == f"hk-workout-{item.external_id}",
                )
            )

        for habit in matched_habits:
            if habit.id in covered_habit_ids:
                continue
            val = _workout_value_for_habit(habit, item.duration_minutes)
            upsert_habit_log(
                db,
                habit,
                HabitLogCreate(
                    log_date=item.workout_date,
                    value=val,
                    mode="set",
                    source=HabitLogSource.APPLE_HEALTH,
                    external_id=f"hk-workout-{item.external_id}",
                    note=f"{item.activity_name} · {round(item.duration_minutes)} min",
                ),
                today=today,
            )
            habit_logs_upserted += 1

    _save_setting_dict(
        db,
        HEALTH_SYNC_STATE_KEY,
        {
            "last_synced_at": now.isoformat(),
            "last_device_name": payload.device_name,
            "last_sleep_count": len(payload.sleep_nights),
            "last_workout_count": len(payload.workouts),
        },
        commit=False,
    )
    db.commit()

    return HealthSyncResponse(
        sleep_upserted=sleep_upserted,
        workouts_upserted=workouts_upserted,
        workouts_counted=workouts_counted,
        workouts_excluded=workouts_excluded,
        habit_logs_upserted=habit_logs_upserted,
        tasks_completed=tasks_completed,
        completed_task_ids=completed_task_ids,
        completed_task_titles=completed_task_titles,
        synced_at=now,
    )


def _to_sleep_out(
    night: HealthSleepNight,
    sleep_habit: Habit | None,
    sleep_target_hours: float | None,
) -> HealthSleepNightOut:
    total_hours = round(night.total_sleep_minutes / 60.0, 2)
    meets_target: bool | None = None
    if sleep_habit is not None and sleep_target_hours is not None:
        if sleep_habit.direction == HabitDirection.AT_MOST.value:
            meets_target = total_hours <= sleep_target_hours
        else:
            meets_target = total_hours >= sleep_target_hours

    return HealthSleepNightOut(
        id=night.id,
        sleep_date=night.sleep_date,
        total_sleep_minutes=night.total_sleep_minutes,
        total_sleep_hours=total_hours,
        in_bed_minutes=night.in_bed_minutes,
        awake_minutes=night.awake_minutes,
        rem_minutes=night.rem_minutes,
        core_minutes=night.core_minutes,
        deep_minutes=night.deep_minutes,
        bedtime_at=night.bedtime_at,
        wake_at=night.wake_at,
        source_name=night.source_name,
        external_id=night.external_id,
        meets_target=meets_target,
        synced_at=night.synced_at,
    )


def _to_workout_out(workout: HealthWorkout) -> HealthWorkoutOut:
    return HealthWorkoutOut(
        id=workout.id,
        external_id=workout.external_id,
        workout_date=workout.workout_date,
        activity_type=workout.activity_type,
        activity_name=workout.activity_name,
        started_at=workout.started_at,
        ended_at=workout.ended_at,
        duration_minutes=workout.duration_minutes,
        active_energy_kcal=workout.active_energy_kcal,
        distance_meters=workout.distance_meters,
        avg_heart_rate=workout.avg_heart_rate,
        is_indoor=workout.is_indoor,
        source_name=workout.source_name,
        counts_for_habits=workout.counts_for_habits,
        matched_task_id=workout.matched_task_id,
        matched_task_title=workout.matched_task.title if workout.matched_task else None,
        synced_at=workout.synced_at,
    )


def _get_sleep_habit_and_target(db: Session) -> tuple[Habit | None, float | None]:
    sleep_habit = db.scalar(
        select(Habit)
        .where(
            Habit.status == HabitStatus.ACTIVE.value,
            Habit.health_metric_key == "sleep_hours",
        )
        .order_by(Habit.sort_order.asc(), Habit.created_at.asc())
    )
    if sleep_habit is None:
        return None, None
    if (sleep_habit.unit or "").strip().lower() in _MINUTE_UNITS:
        target_hours = round(float(sleep_habit.target_value) / 60.0, 2)
    else:
        target_hours = round(float(sleep_habit.target_value), 2)
    return sleep_habit, target_hours


def list_sleep_nights(
    db: Session, *, start_date: date | None = None, end_date: date | None = None
) -> list[HealthSleepNightOut]:
    """List synced sleep nights filtered by optional date range."""
    sleep_habit, sleep_target_hours = _get_sleep_habit_and_target(db)
    stmt = select(HealthSleepNight)
    if start_date is not None:
        stmt = stmt.where(HealthSleepNight.sleep_date >= start_date)
    if end_date is not None:
        stmt = stmt.where(HealthSleepNight.sleep_date <= end_date)
    rows = db.scalars(stmt.order_by(HealthSleepNight.sleep_date.desc())).all()
    return [_to_sleep_out(n, sleep_habit, sleep_target_hours) for n in rows]


def list_workouts(
    db: Session,
    *,
    start_date: date | None = None,
    end_date: date | None = None,
    counted_only: bool = False,
) -> list[HealthWorkoutOut]:
    """List synced workouts filtered by optional date range and counted_only flag."""
    stmt = select(HealthWorkout).options(joinedload(HealthWorkout.matched_task))
    if start_date is not None:
        stmt = stmt.where(HealthWorkout.workout_date >= start_date)
    if end_date is not None:
        stmt = stmt.where(HealthWorkout.workout_date <= end_date)
    if counted_only:
        stmt = stmt.where(HealthWorkout.counts_for_habits.is_(True))
    rows = db.scalars(stmt.order_by(HealthWorkout.started_at.desc())).all()
    return [_to_workout_out(w) for w in rows]


def build_health_summary(db: Session, days: int = 14) -> HealthSummaryOut:
    """Build aggregated Apple Health summary for the last `days` days."""
    cfg = get_health_settings(db)
    state = get_health_sync_state(db)
    today = today_local()
    start_date = today - timedelta(days=days - 1)

    sleep_habit, sleep_target_hours = _get_sleep_habit_and_target(db)
    sleep_rows = db.scalars(
        select(HealthSleepNight)
        .where(HealthSleepNight.sleep_date >= start_date)
        .order_by(HealthSleepNight.sleep_date.desc())
    ).all()
    recent_sleep = [_to_sleep_out(n, sleep_habit, sleep_target_hours) for n in sleep_rows]

    sleep_nights_total = len(recent_sleep)
    sleep_nights_passed = sum(1 for n in recent_sleep if n.meets_target is True)
    sleep_avg_hours = (
        round(sum(n.total_sleep_hours for n in recent_sleep) / sleep_nights_total, 2)
        if sleep_nights_total > 0
        else None
    )

    workout_rows = db.scalars(
        select(HealthWorkout)
        .options(joinedload(HealthWorkout.matched_task))
        .where(HealthWorkout.workout_date >= start_date)
        .order_by(HealthWorkout.started_at.desc())
    ).all()
    recent_workouts = [_to_workout_out(w) for w in workout_rows]
    workouts_total_count = len(recent_workouts)
    workouts_counted_count = sum(1 for w in recent_workouts if w.counts_for_habits)
    workouts_total_minutes = round(
        sum(w.duration_minutes for w in recent_workouts if w.counts_for_habits), 1
    )

    return HealthSummaryOut(
        enabled=cfg["enabled"],
        last_synced_at=state["last_synced_at"],
        last_device_name=state["last_device_name"],
        days=days,
        sleep_target_hours=sleep_target_hours,
        sleep_habit_id=sleep_habit.id if sleep_habit else None,
        sleep_avg_hours=sleep_avg_hours,
        sleep_nights_passed=sleep_nights_passed,
        sleep_nights_total=sleep_nights_total,
        latest_sleep=recent_sleep[0] if recent_sleep else None,
        recent_sleep=recent_sleep,
        workouts_total_count=workouts_total_count,
        workouts_counted_count=workouts_counted_count,
        workouts_total_minutes=workouts_total_minutes,
        recent_workouts=recent_workouts,
    )
