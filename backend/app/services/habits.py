from __future__ import annotations

import uuid
from collections import defaultdict
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from typing import Literal
from zoneinfo import ZoneInfo

from sqlalchemy import delete, func, or_, select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.models.habit import (
    Habit,
    HabitCadence,
    HabitDirection,
    HabitLog,
    HabitLogSource,
    HabitLogType,
    HabitMetricType,
    HabitStatus,
)
from app.models.project import Project
from app.models.task import Task
from app.schemas.habit import (
    HabitDayCellOut,
    HabitFreezeCreate,
    HabitLogCreate,
    HabitLogOut,
    HabitOut,
    HabitPeriodStatus,
    PausedInterval,
)
from app.schemas.weekly_review import (
    WeeklyReviewHabitItemOut,
    WeeklyReviewHabitSummaryOut,
)

_MINUTE_UNITS = {"min", "minuti", "m", "mins", "minutes"}
_IN_PROGRESS_STATUSES: set[HabitPeriodStatus] = {"pending", "partial", "in_progress", "on_track"}
_STREAK_PRESERVING_STATUSES: set[HabitPeriodStatus] = {"frozen", "rest", "paused"}


class HabitValidationError(ValueError):
    """Raised when a habit operation violates domain rules (HTTP 422)."""


class HabitConflictError(ValueError):
    """Raised when a habit operation conflicts with existing state (HTTP 409)."""


def today_local() -> date:
    """Return today's date in the configured application timezone."""
    return datetime.now(ZoneInfo(settings.app_timezone)).date()


def _week_monday(d: date) -> date:
    return d - timedelta(days=d.weekday())


def is_date_paused(habit: Habit, d: date) -> bool:
    """Return True if date d falls inside any paused interval on habit."""
    for interval in habit.paused_intervals or []:
        start_raw = interval.get("start")
        end_raw = interval.get("end")
        if not start_raw:
            continue
        start_d = date.fromisoformat(start_raw) if isinstance(start_raw, str) else start_raw
        end_d = (
            date.fromisoformat(end_raw)
            if isinstance(end_raw, str)
            else end_raw
        )
        if start_d <= d and (end_d is None or d <= end_d):
            return True
    return False


def apply_status_transition(habit: Habit, new_status: HabitStatus | str, today: date) -> None:
    """Update habit status and maintain paused_intervals cleanly."""
    target_status = HabitStatus(new_status).value
    prev_status = habit.status
    if target_status == prev_status:
        return

    intervals = [dict(item) for item in (habit.paused_intervals or [])]

    if target_status == HabitStatus.PAUSED.value:
        has_open = any(item.get("end") is None for item in intervals)
        if not has_open:
            intervals.append({"start": today.isoformat(), "end": None})
        habit.paused_intervals = intervals
    elif any(item.get("end") is None for item in intervals):
        updated: list[dict[str, str | None]] = []
        for item in intervals:
            if item.get("end") is None:
                start_raw = item.get("start")
                start_d = (
                    date.fromisoformat(start_raw)
                    if isinstance(start_raw, str)
                    else (start_raw or today)
                )
                if start_d < today:
                    updated.append(
                        {
                            "start": start_d.isoformat(),
                            "end": (today - timedelta(days=1)).isoformat(),
                        }
                    )
                # Same-day pause & resume/archive: drop the interval.
            else:
                updated.append(item)
        habit.paused_intervals = updated

    habit.status = target_status


def _group_logs_by_date(logs: Sequence[HabitLog]) -> dict[date, list[HabitLog]]:
    grouped: dict[date, list[HabitLog]] = defaultdict(list)
    for log in logs:
        grouped[log.log_date].append(log)
    return grouped


def _entry_sum(logs: Sequence[HabitLog]) -> tuple[float, bool, bool, bool]:
    """Return (entry_sum, has_entry, has_task_log, has_freeze)."""
    total = 0.0
    has_entry = False
    has_task_log = False
    has_freeze = False
    for log in logs:
        if log.log_type == HabitLogType.FREEZE.value:
            has_freeze = True
        elif log.log_type == HabitLogType.ENTRY.value:
            has_entry = True
            total += float(log.value)
            if log.source == HabitLogSource.TASK.value:
                has_task_log = True
    return total, has_entry, has_task_log, has_freeze


def evaluate_day_cell(
    habit: Habit,
    d: date,
    today: date,
    day_logs: Sequence[HabitLog],
    *,
    week_status: HabitPeriodStatus | None = None,
) -> HabitDayCellOut:
    """Evaluate a single date into a HabitDayCellOut."""
    total, has_entry, has_task_log, has_freeze = _entry_sum(day_logs)
    target = float(habit.target_value)

    if d > today:
        status: HabitPeriodStatus = "future"
    elif d < habit.start_date:
        status = "rest"
    elif is_date_paused(habit, d):
        status = "paused"
    elif has_freeze:
        status = "frozen"
    elif habit.cadence_type == HabitCadence.WEEKLY.value:
        if has_entry:
            if habit.direction == HabitDirection.AT_MOST.value and week_status == "exceeded":
                status = "exceeded"
            else:
                status = "completed"
        elif week_status in {"completed", "on_track"}:
            status = "rest"
        elif week_status == "frozen":
            status = "frozen"
        elif _week_monday(d) == _week_monday(today):
            status = "pending"
        else:
            status = "missed"
    else:
        is_scheduled = (
            habit.cadence_type != HabitCadence.WEEKDAYS.value
            or d.weekday() in (habit.target_weekdays or [])
        )
        if not is_scheduled:
            if (
                habit.direction == HabitDirection.AT_LEAST.value
                and has_entry
                and total >= target
            ) or (
                habit.direction == HabitDirection.AT_MOST.value
                and has_entry
                and total <= target
            ):
                status = "completed"
            else:
                status = "rest"
        elif habit.direction == HabitDirection.AT_LEAST.value:
            if total >= target:
                status = "completed"
            elif d == today:
                status = "partial" if total > 0 else "pending"
            else:
                status = "missed"
        else:  # AT_MOST
            if not has_entry:
                status = "pending" if d == today else "missed"
            elif total <= target:
                status = "completed"
            else:
                status = "exceeded"

    return HabitDayCellOut(
        date=d,
        status=status,
        value=total,
        target=target,
        has_task_log=has_task_log,
        has_freeze=has_freeze,
    )


def evaluate_week_status(
    habit: Habit,
    week_start: date,
    today: date,
    week_logs: Sequence[HabitLog],
) -> tuple[HabitPeriodStatus, float]:
    """Evaluate an ISO week (Mon..Sun) for a weekly habit."""
    if week_start > today:
        return "future", 0.0

    all_paused = all(is_date_paused(habit, week_start + timedelta(days=i)) for i in range(7))
    if all_paused:
        return "paused", 0.0

    total, has_entry, _has_task_log, has_freeze = _entry_sum(week_logs)
    if has_freeze:
        return "frozen", total

    target = float(habit.target_value)
    is_current_week = week_start == _week_monday(today)

    if habit.direction == HabitDirection.AT_LEAST.value:
        if total >= target:
            return "completed", total
        if is_current_week:
            return ("in_progress" if total > 0 else "pending"), total
        return "missed", total

    # AT_MOST
    if total > target:
        return "exceeded", total
    if has_entry:
        return ("on_track" if is_current_week else "completed"), total
    return ("pending" if is_current_week else "missed"), total


def _compute_streaks_from_statuses(statuses: Sequence[HabitPeriodStatus]) -> tuple[int, int]:
    """Compute (current_streak, best_streak) from chronological period statuses ending at today."""
    best = 0
    running = 0
    for st in statuses:
        if st == "completed":
            running += 1
            if running > best:
                best = running
        elif st in _STREAK_PRESERVING_STATUSES:
            continue
        elif st in _IN_PROGRESS_STATUSES:
            # Current period still in progress doesn't reset best or add to it yet.
            continue
        else:
            running = 0

    # Current streak walks backwards from the latest period
    current = 0
    if not statuses:
        return 0, best

    idx = len(statuses) - 1
    if statuses[idx] == "exceeded":
        return 0, best
    if statuses[idx] in _IN_PROGRESS_STATUSES:
        idx -= 1

    while idx >= 0:
        st = statuses[idx]
        if st == "completed":
            current += 1
        elif st in _STREAK_PRESERVING_STATUSES:
            pass
        else:
            break
        idx -= 1

    return current, best


def _compute_adherence(statuses: Sequence[HabitPeriodStatus], window: int) -> float:
    """Compute adherence percentage (0.0..100.0) over the last `window` periods."""
    relevant = statuses[-window:] if len(statuses) > window else statuses
    evaluated = [
        st
        for st in relevant
        if st not in {"rest", "paused", "future"} and st not in _IN_PROGRESS_STATUSES
    ]
    if not evaluated:
        return 0.0
    completed_count = sum(1 for st in evaluated if st == "completed")
    return round((completed_count / len(evaluated)) * 100.0, 1)


@dataclass
class _ComputedMetrics:
    today_status: HabitPeriodStatus
    today_value: float
    today_has_task_log: bool
    current_period_status: HabitPeriodStatus
    current_period_value: float
    current_period_target: float
    current_period_progress: float
    current_streak: int
    best_streak: int
    streak_unit: Literal["days", "weeks"]
    adherence_30d: float
    freezes_used_this_month: int
    can_freeze_previous_period: bool
    previous_missed_date: date | None
    recent_history: list[HabitDayCellOut]


def compute_habit_metrics(habit: Habit, logs: Sequence[HabitLog], today: date) -> _ComputedMetrics:
    by_date = _group_logs_by_date(logs)
    target = float(habit.target_value)

    freezes_used_this_month = sum(
        1
        for log in logs
        if log.log_type == HabitLogType.FREEZE.value
        and log.log_date.year == today.year
        and log.log_date.month == today.month
    )

    today_logs = by_date.get(today, [])
    today_val, _, today_has_task_log, _ = _entry_sum(today_logs)

    if habit.cadence_type == HabitCadence.WEEKLY.value:
        streak_unit: Literal["days", "weeks"] = "weeks"
        first_monday = _week_monday(habit.start_date)
        current_monday = _week_monday(today)

        week_statuses: list[HabitPeriodStatus] = []
        week_values: list[float] = []
        week_mondays: list[date] = []
        cursor = first_monday
        while cursor <= current_monday:
            w_logs: list[HabitLog] = []
            for i in range(7):
                w_logs.extend(by_date.get(cursor + timedelta(days=i), []))
            st, val = evaluate_week_status(habit, cursor, today, w_logs)
            week_statuses.append(st)
            week_values.append(val)
            week_mondays.append(cursor)
            cursor += timedelta(days=7)

        current_period_status = week_statuses[-1] if week_statuses else "pending"
        current_period_value = week_values[-1] if week_values else 0.0
        current_streak, best_streak = _compute_streaks_from_statuses(week_statuses)
        adherence_30d = _compute_adherence(week_statuses, window=12)

        today_cell = evaluate_day_cell(
            habit, today, today, today_logs, week_status=current_period_status
        )
        today_status = today_cell.status

        # Check if previous week was missed and can be frozen
        previous_missed_date: date | None = None
        can_freeze_previous_period = False
        if len(week_statuses) >= 2 and week_statuses[-2] == "missed":
            previous_missed_date = week_mondays[-2]
            prev_month_freezes = sum(
                1
                for log in logs
                if log.log_type == HabitLogType.FREEZE.value
                and log.log_date.year == previous_missed_date.year
                and log.log_date.month == previous_missed_date.month
            )
            can_freeze_previous_period = prev_month_freezes < habit.freeze_allowance_per_month

        week_status_map = dict(zip(week_mondays, week_statuses, strict=True))
        recent_history = [
            evaluate_day_cell(
                habit,
                d,
                today,
                by_date.get(d, []),
                week_status=week_status_map.get(_week_monday(d)),
            )
            for d in (today - timedelta(days=offset) for offset in range(6, -1, -1))
        ]
    else:
        streak_unit = "days"
        day_statuses: list[HabitPeriodStatus] = []
        day_dates: list[date] = []
        cursor = min(habit.start_date, today)
        while cursor <= today:
            cell = evaluate_day_cell(habit, cursor, today, by_date.get(cursor, []))
            if cursor >= habit.start_date:
                day_statuses.append(cell.status)
                day_dates.append(cursor)
            cursor += timedelta(days=1)

        today_cell = evaluate_day_cell(habit, today, today, today_logs)
        today_status = today_cell.status
        current_period_status = today_status
        current_period_value = today_val
        current_streak, best_streak = _compute_streaks_from_statuses(day_statuses)
        adherence_30d = _compute_adherence(day_statuses, window=30)

        # Previous scheduled non-paused day
        previous_missed_date = None
        can_freeze_previous_period = False
        for i in range(len(day_statuses) - 2, -1, -1):
            st = day_statuses[i]
            if st in {"rest", "paused"}:
                continue
            if st == "missed":
                previous_missed_date = day_dates[i]
                prev_month_freezes = sum(
                    1
                    for log in logs
                    if log.log_type == HabitLogType.FREEZE.value
                    and log.log_date.year == previous_missed_date.year
                    and log.log_date.month == previous_missed_date.month
                )
                can_freeze_previous_period = prev_month_freezes < habit.freeze_allowance_per_month
            break

        recent_history = [
            evaluate_day_cell(habit, d, today, by_date.get(d, []))
            for d in (today - timedelta(days=offset) for offset in range(6, -1, -1))
        ]

    if habit.direction == HabitDirection.AT_LEAST.value:
        progress = min(1.0, max(0.0, current_period_value / target)) if target > 0 else 1.0
    else:
        progress = (
            1.0 if current_period_status in {"completed", "on_track", "frozen"} else 0.0
        )

    return _ComputedMetrics(
        today_status=today_status,
        today_value=today_val,
        today_has_task_log=today_has_task_log,
        current_period_status=current_period_status,
        current_period_value=current_period_value,
        current_period_target=target,
        current_period_progress=round(progress, 4),
        current_streak=current_streak,
        best_streak=best_streak,
        streak_unit=streak_unit,
        adherence_30d=adherence_30d,
        freezes_used_this_month=freezes_used_this_month,
        can_freeze_previous_period=can_freeze_previous_period,
        previous_missed_date=previous_missed_date,
        recent_history=recent_history,
    )


def build_history_cells(
    habit: Habit,
    logs: Sequence[HabitLog],
    start_date: date,
    end_date: date,
    today: date,
) -> list[HabitDayCellOut]:
    """Build daily HabitDayCellOut list for [start_date, end_date]."""
    by_date = _group_logs_by_date(logs)
    week_status_map: dict[date, HabitPeriodStatus] = {}
    if habit.cadence_type == HabitCadence.WEEKLY.value:
        cursor = _week_monday(start_date)
        end_monday = _week_monday(end_date)
        while cursor <= end_monday:
            w_logs: list[HabitLog] = []
            for i in range(7):
                w_logs.extend(by_date.get(cursor + timedelta(days=i), []))
            st, _ = evaluate_week_status(habit, cursor, today, w_logs)
            week_status_map[cursor] = st
            cursor += timedelta(days=7)

    cells: list[HabitDayCellOut] = []
    d = start_date
    while d <= end_date:
        w_st = week_status_map.get(_week_monday(d)) if week_status_map else None
        cells.append(evaluate_day_cell(habit, d, today, by_date.get(d, []), week_status=w_st))
        d += timedelta(days=1)
    return cells


def upsert_habit_log(
    db: Session,
    habit: Habit,
    payload: HabitLogCreate,
    today: date,
) -> HabitLog | None:
    """Create, increment, set, or uncheck-delete a habit entry log."""
    log_date = payload.log_date or today
    source = payload.source.value

    if payload.external_id is not None:
        existing = db.scalar(
            select(HabitLog).where(
                HabitLog.habit_id == habit.id,
                HabitLog.source == source,
                HabitLog.external_id == payload.external_id,
            )
        )
        if existing is not None:
            existing.value = float(payload.value)
            existing.log_date = log_date
            if payload.note is not None:
                existing.note = payload.note
            existing.updated_at = datetime.now(UTC)
            return existing

        log = HabitLog(
            habit_id=habit.id,
            log_date=log_date,
            log_type=HabitLogType.ENTRY.value,
            value=float(payload.value),
            source=source,
            external_id=payload.external_id,
            note=payload.note,
        )
        db.add(log)
        return log

    existing_manual = db.scalar(
        select(HabitLog).where(
            HabitLog.habit_id == habit.id,
            HabitLog.log_date == log_date,
            HabitLog.log_type == HabitLogType.ENTRY.value,
            HabitLog.source == source,
            HabitLog.task_id.is_(None),
            HabitLog.external_id.is_(None),
        )
    )

    if payload.mode == "set":
        if (
            habit.direction == HabitDirection.AT_LEAST.value
            and habit.metric_type == HabitMetricType.BOOLEAN.value
            and payload.value == 0
        ):
            if existing_manual is not None:
                db.delete(existing_manual)
            return None

        # Account for non-manual logs (task / apple_health / mcp) on the same day
        # so setting a target daily total adjusts only the manual contribution.
        day_entries = db.scalars(
            select(HabitLog).where(
                HabitLog.habit_id == habit.id,
                HabitLog.log_date == log_date,
                HabitLog.log_type == HabitLogType.ENTRY.value,
            )
        ).all()
        other_total = sum(
            float(e.value)
            for e in day_entries
            if existing_manual is None or e.id != existing_manual.id
        )
        desired_value = max(0.0, float(payload.value) - other_total)

        if (
            other_total > 0
            and desired_value == 0.0
            and habit.direction == HabitDirection.AT_LEAST.value
        ):
            if existing_manual is not None:
                db.delete(existing_manual)
            return None

        if existing_manual is not None:
            existing_manual.value = desired_value
            if payload.note is not None:
                existing_manual.note = payload.note
            existing_manual.updated_at = datetime.now(UTC)
            return existing_manual

        log = HabitLog(
            habit_id=habit.id,
            log_date=log_date,
            log_type=HabitLogType.ENTRY.value,
            value=desired_value,
            source=source,
            note=payload.note,
        )
        db.add(log)
        return log

    # mode == "increment"
    if existing_manual is not None:
        existing_manual.value = max(0.0, float(existing_manual.value) + float(payload.value))
        if payload.note is not None:
            existing_manual.note = payload.note
        existing_manual.updated_at = datetime.now(UTC)
        return existing_manual

    log = HabitLog(
        habit_id=habit.id,
        log_date=log_date,
        log_type=HabitLogType.ENTRY.value,
        value=max(0.0, float(payload.value)),
        source=source,
        note=payload.note,
    )
    db.add(log)
    return log


def apply_habit_freeze(
    db: Session,
    habit: Habit,
    payload: HabitFreezeCreate,
    today: date,
) -> HabitLog:
    """Apply a streak freeze to a date (or its week for weekly habits)."""
    target_date = payload.log_date or today
    if target_date > today:
        raise HabitValidationError("Cannot apply a streak freeze to a future date")
    if target_date < habit.start_date:
        raise HabitValidationError("Cannot apply a streak freeze before the habit start date")

    logs = db.scalars(select(HabitLog).where(HabitLog.habit_id == habit.id)).all()

    used_in_month = sum(
        1
        for log in logs
        if log.log_type == HabitLogType.FREEZE.value
        and log.log_date.year == target_date.year
        and log.log_date.month == target_date.month
    )
    if used_in_month >= habit.freeze_allowance_per_month:
        raise HabitValidationError("Monthly streak freeze allowance exhausted")

    if habit.cadence_type == HabitCadence.WEEKLY.value:
        week_start = _week_monday(target_date)
        week_logs = [
            log
            for log in logs
            if week_start <= log.log_date <= week_start + timedelta(days=6)
        ]
        week_status, _ = evaluate_week_status(habit, week_start, today, week_logs)
        if week_status == "frozen":
            raise HabitConflictError("This week is already frozen")
        if week_status == "completed":
            raise HabitConflictError("This week is already completed")
        if week_status in {"paused", "rest", "future", "exceeded"}:
            raise HabitValidationError(f"Cannot apply a streak freeze to a '{week_status}' week")
    else:
        day_logs = [log for log in logs if log.log_date == target_date]
        cell = evaluate_day_cell(habit, target_date, today, day_logs)
        if cell.status == "frozen":
            raise HabitConflictError("This date is already frozen")
        if cell.status == "completed":
            raise HabitConflictError("This date is already completed")
        if cell.status in {"paused", "rest", "future", "exceeded"}:
            raise HabitValidationError(f"Cannot apply a streak freeze to a '{cell.status}' date")

    freeze_log = HabitLog(
        habit_id=habit.id,
        log_date=target_date,
        log_type=HabitLogType.FREEZE.value,
        value=0.0,
        source=HabitLogSource.MANUAL.value,
        note=payload.note,
    )
    db.add(freeze_log)
    return freeze_log


def ancestor_project_ids(db: Session, project_id: uuid.UUID | None) -> list[uuid.UUID]:
    """Return [project_id, parent_id, ...] guarding against cycles."""
    if project_id is None:
        return []
    ids: list[uuid.UUID] = []
    visited: set[uuid.UUID] = set()
    current_id: uuid.UUID | None = project_id
    while current_id is not None and current_id not in visited:
        visited.add(current_id)
        ids.append(current_id)
        current_id = db.scalar(select(Project.parent_id).where(Project.id == current_id))
    return ids


def _task_log_value_for_habit(habit: Habit, task: Task) -> float:
    if habit.metric_type in {HabitMetricType.BOOLEAN.value, HabitMetricType.COUNT.value}:
        return 1.0
    if (
        habit.metric_type == HabitMetricType.QUANTITY.value
        and habit.unit
        and habit.unit.strip().lower() in _MINUTE_UNITS
        and task.estimated_minutes is not None
    ):
        return float(task.estimated_minutes)
    return float(habit.target_value) if habit.target_value > 0 else 1.0


def sync_habit_logs_on_task_done(
    db: Session,
    task: Task,
    reference_date: date | None = None,
) -> list[HabitLog]:
    """Create habit logs for active habits linked directly or via project hierarchy."""
    project_ids = ancestor_project_ids(db, task.project_id)
    conditions = []
    if task.habit_id is not None:
        conditions.append(Habit.id == task.habit_id)
    if project_ids:
        conditions.append(Habit.linked_project_id.in_(project_ids))

    if not conditions:
        return []

    matched_habits = db.scalars(
        select(Habit).where(
            Habit.status == HabitStatus.ACTIVE.value,
            or_(*conditions),
        )
    ).all()

    if not matched_habits:
        return []

    seen_ids: set[uuid.UUID] = set()
    unique_habits: list[Habit] = []
    for h in matched_habits:
        if h.id not in seen_ids:
            seen_ids.add(h.id)
            unique_habits.append(h)

    existing_habit_ids = set(
        db.scalars(
            select(HabitLog.habit_id).where(
                HabitLog.task_id == task.id,
                HabitLog.habit_id.in_([h.id for h in unique_habits]),
            )
        ).all()
    )

    log_date = reference_date or today_local()
    created: list[HabitLog] = []
    for h in unique_habits:
        if h.id in existing_habit_ids:
            continue
        log = HabitLog(
            habit_id=h.id,
            log_date=log_date,
            log_type=HabitLogType.ENTRY.value,
            value=_task_log_value_for_habit(h, task),
            source=HabitLogSource.TASK.value,
            task_id=task.id,
        )
        db.add(log)
        created.append(log)

    return created


def remove_habit_logs_on_task_reopen(db: Session, task: Task) -> int:
    """Remove task-sourced habit logs when a task is reopened."""
    result = db.execute(
        delete(HabitLog).where(
            HabitLog.task_id == task.id,
            HabitLog.source == HabitLogSource.TASK.value,
        )
    )
    return int(result.rowcount or 0)


def to_habit_log_out(log: HabitLog) -> HabitLogOut:
    return HabitLogOut(
        id=log.id,
        habit_id=log.habit_id,
        log_date=log.log_date,
        log_type=HabitLogType(log.log_type),
        value=float(log.value),
        source=HabitLogSource(log.source),
        task_id=log.task_id,
        task_title=log.task.title if log.task else None,
        external_id=log.external_id,
        note=log.note,
        created_at=log.created_at,
        updated_at=log.updated_at,
    )


def build_habits_out(
    db: Session,
    habits: Sequence[Habit],
    reference_date: date | None = None,
) -> list[HabitOut]:
    """Batch-build HabitOut objects without N+1 queries."""
    if not habits:
        return []

    today = reference_date or today_local()
    habit_ids = [h.id for h in habits]

    all_logs = db.scalars(
        select(HabitLog)
        .where(HabitLog.habit_id.in_(habit_ids))
        .order_by(HabitLog.log_date.asc(), HabitLog.created_at.asc())
    ).all()
    logs_by_habit: dict[uuid.UUID, list[HabitLog]] = defaultdict(list)
    for log in all_logs:
        logs_by_habit[log.habit_id].append(log)

    task_counts_rows = db.execute(
        select(Task.habit_id, func.count(Task.id))
        .where(Task.habit_id.in_(habit_ids))
        .group_by(Task.habit_id)
    ).all()
    task_counts = {row[0]: int(row[1]) for row in task_counts_rows if row[0] is not None}

    results: list[HabitOut] = []
    for habit in habits:
        metrics = compute_habit_metrics(habit, logs_by_habit.get(habit.id, []), today)
        paused_intervals = [
            PausedInterval.model_validate(item) for item in (habit.paused_intervals or [])
        ]
        results.append(
            HabitOut(
                id=habit.id,
                title=habit.title,
                description=habit.description,
                icon=habit.icon,
                color=habit.color,
                cadence_type=HabitCadence(habit.cadence_type),
                target_weekdays=habit.target_weekdays,
                metric_type=HabitMetricType(habit.metric_type),
                direction=HabitDirection(habit.direction),
                target_value=float(habit.target_value),
                unit=habit.unit,
                status=HabitStatus(habit.status),
                paused_intervals=paused_intervals,
                freeze_allowance_per_month=habit.freeze_allowance_per_month,
                start_date=habit.start_date,
                area_id=habit.area_id,
                goal_id=habit.goal_id,
                linked_project_id=habit.linked_project_id,
                health_metric_key=habit.health_metric_key,
                sort_order=habit.sort_order,
                created_at=habit.created_at,
                updated_at=habit.updated_at,
                area_name=habit.area.name if habit.area else None,
                goal_title=habit.goal.title if habit.goal else None,
                linked_project_name=(
                    habit.linked_project.name if habit.linked_project else None
                ),
                today_status=metrics.today_status,
                today_value=metrics.today_value,
                current_period_status=metrics.current_period_status,
                current_period_value=metrics.current_period_value,
                current_period_target=metrics.current_period_target,
                current_period_progress=metrics.current_period_progress,
                current_streak=metrics.current_streak,
                best_streak=metrics.best_streak,
                streak_unit=metrics.streak_unit,
                adherence_30d=metrics.adherence_30d,
                freezes_used_this_month=metrics.freezes_used_this_month,
                can_freeze_previous_period=metrics.can_freeze_previous_period,
                previous_missed_date=metrics.previous_missed_date,
                recent_history=metrics.recent_history,
                linked_tasks_count=task_counts.get(habit.id, 0),
                today_has_task_log=metrics.today_has_task_log,
            )
        )
    return results


def build_habit_out(
    db: Session,
    habit: Habit,
    reference_date: date | None = None,
) -> HabitOut:
    return build_habits_out(db, [habit], reference_date=reference_date)[0]


def build_weekly_habit_summary(
    db: Session,
    week_start_date: date,
    reference_date: date | None = None,
) -> WeeklyReviewHabitSummaryOut:
    """Build per-habit and overall adherence summary for a review's ISO week."""
    today = reference_date or today_local()
    week_end_date = week_start_date + timedelta(days=6)
    effective_end = min(week_end_date, today)

    habits = db.scalars(
        select(Habit)
        .where(
            Habit.status != HabitStatus.ARCHIVED.value,
            Habit.start_date <= week_end_date,
        )
        .order_by(Habit.sort_order.asc(), Habit.created_at.asc())
    ).all()

    if not habits:
        return WeeklyReviewHabitSummaryOut(
            week_start_date=week_start_date,
            week_end_date=week_end_date,
            active_habits_count=0,
            overall_adherence_pct=0.0,
            items=[],
        )

    habit_ids = [h.id for h in habits]
    all_logs = db.scalars(
        select(HabitLog)
        .where(HabitLog.habit_id.in_(habit_ids))
        .order_by(HabitLog.log_date.asc(), HabitLog.created_at.asc())
    ).all()
    logs_by_habit: dict[uuid.UUID, list[HabitLog]] = defaultdict(list)
    for log in all_logs:
        logs_by_habit[log.habit_id].append(log)

    items: list[WeeklyReviewHabitItemOut] = []
    non_paused_adherences: list[float] = []
    active_habits_count = 0

    for habit in habits:
        if habit.status == HabitStatus.ACTIVE.value:
            active_habits_count += 1

        habit_logs = logs_by_habit.get(habit.id, [])
        metrics = compute_habit_metrics(habit, habit_logs, today)
        by_date = _group_logs_by_date(habit_logs)

        week_logs = [
            log for log in habit_logs if week_start_date <= log.log_date <= week_end_date
        ]
        week_value, _, _, _ = _entry_sum(week_logs)

        if week_start_date > today:
            status = "paused" if habit.status == HabitStatus.PAUSED.value else "in_progress"
            completed_periods = 0
            scheduled_periods = 0
            week_target = 0.0
            adherence_pct = 0.0
        elif habit.cadence_type == HabitCadence.WEEKLY.value:
            w_status, _ = evaluate_week_status(habit, week_start_date, today, week_logs)
            week_target = float(habit.target_value)
            if w_status == "paused":
                status = "paused"
                completed_periods = 0
                scheduled_periods = 0
                adherence_pct = 0.0
            else:
                scheduled_periods = 1
                if w_status == "completed":
                    status = "completed"
                    completed_periods = 1
                    adherence_pct = 100.0
                elif w_status == "frozen":
                    status = "frozen"
                    completed_periods = 0
                    adherence_pct = 0.0
                elif w_status == "exceeded":
                    status = "exceeded"
                    completed_periods = 0
                    adherence_pct = 0.0
                elif w_status in {"in_progress", "pending", "on_track"}:
                    status = "in_progress"
                    completed_periods = 1 if w_status == "on_track" else 0
                    if habit.direction == HabitDirection.AT_LEAST.value:
                        adherence_pct = (
                            round(min(100.0, (week_value / week_target) * 100.0), 1)
                            if week_target > 0
                            else 100.0
                        )
                    else:
                        adherence_pct = 100.0 if w_status == "on_track" else 0.0
                else:
                    status = "missed"
                    completed_periods = 0
                    if habit.direction == HabitDirection.AT_LEAST.value:
                        adherence_pct = (
                            round(min(100.0, (week_value / week_target) * 100.0), 1)
                            if week_target > 0
                            else 0.0
                        )
                    else:
                        adherence_pct = 0.0
        else:
            scheduled_periods = 0
            completed_periods = 0
            frozen_days = 0
            exceeded_days = 0
            in_progress_days = 0
            saw_paused = False

            d = week_start_date
            while d <= effective_end:
                cell = evaluate_day_cell(habit, d, today, by_date.get(d, []))
                if cell.status == "paused":
                    saw_paused = True
                elif cell.status not in {"rest", "future"}:
                    if d == today and cell.status in {"pending", "partial"}:
                        in_progress_days += 1
                    else:
                        scheduled_periods += 1
                        if cell.status == "completed":
                            completed_periods += 1
                        elif cell.status == "frozen":
                            frozen_days += 1
                        elif cell.status == "exceeded":
                            exceeded_days += 1
                        elif cell.status in {"pending", "partial"}:
                            in_progress_days += 1
                d += timedelta(days=1)

            week_target = (
                float(scheduled_periods)
                if habit.metric_type == HabitMetricType.BOOLEAN.value
                else round(float(habit.target_value) * scheduled_periods, 2)
            )
            adherence_pct = (
                round((completed_periods / scheduled_periods) * 100.0, 1)
                if scheduled_periods > 0
                else 0.0
            )

            if scheduled_periods == 0:
                status = (
                    "paused"
                    if (saw_paused or habit.status == HabitStatus.PAUSED.value)
                    else "in_progress"
                )
            elif exceeded_days > 0 and habit.direction == HabitDirection.AT_MOST.value:
                status = "exceeded"
            elif completed_periods == scheduled_periods:
                status = "completed"
            elif frozen_days > 0 and (completed_periods + frozen_days) == scheduled_periods:
                status = "frozen"
            elif in_progress_days > 0 or (completed_periods > 0 and today <= week_end_date):
                status = "in_progress"
            else:
                status = "missed"

        if status != "paused" and scheduled_periods > 0:
            non_paused_adherences.append(adherence_pct)

        items.append(
            WeeklyReviewHabitItemOut(
                habit_id=habit.id,
                title=habit.title,
                icon=habit.icon,
                color=habit.color,
                cadence_type=habit.cadence_type,
                direction=habit.direction,
                unit=habit.unit,
                completed_periods=completed_periods,
                scheduled_periods=scheduled_periods,
                week_value=round(week_value, 2),
                week_target=week_target,
                adherence_pct=adherence_pct,
                status=status,
                current_streak=metrics.current_streak,
                streak_unit=metrics.streak_unit,
            )
        )

    overall_adherence = (
        round(sum(non_paused_adherences) / len(non_paused_adherences), 1)
        if non_paused_adherences
        else 0.0
    )

    return WeeklyReviewHabitSummaryOut(
        week_start_date=week_start_date,
        week_end_date=week_end_date,
        active_habits_count=active_habits_count,
        overall_adherence_pct=overall_adherence,
        items=items,
    )
