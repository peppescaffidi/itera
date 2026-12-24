from __future__ import annotations

import logging
import uuid
from collections.abc import Sequence
from datetime import UTC, date, datetime
from typing import Any
from zoneinfo import ZoneInfo

from fastapi import BackgroundTasks
from sqlalchemy.orm import Session

from app.core.config import settings
from app.models.habit import Habit, HabitLog, HabitMetricType
from app.models.task import Task
from app.core.database import get_active_user_id, get_current_user_id, set_rls_user_context
from app.models.wiki import ActivityLog
from app.services.task_completion import today_local
from app.services.wiki_storage import get_wiki_storage

logger = logging.getLogger(__name__)

_STATUS_LABELS_IT: dict[str, str] = {
    "inbox": "In arrivo",
    "active": "Attivo",
    "waiting_for": "In attesa",
    "someday_maybe": "Someday Maybe",
    "done": "Completato",
    "archived": "Archiviato",
}


def _format_number(value: float) -> str:
    if float(value).is_integer():
        return str(int(round(value)))
    return f"{value:g}"


def _status_label(status: str) -> str:
    return _STATUS_LABELS_IT.get(status, status)


def record_activity(
    db: Session,
    *,
    event_type: str,
    entity_type: str,
    summary: str,
    entity_id: uuid.UUID | None = None,
    source: str = "web",
    details: dict[str, Any] | None = None,
    occurred_at: datetime | None = None,
    event_date: date | None = None,
) -> ActivityLog:
    """Append an ActivityLog row to the caller's SQLAlchemy session without committing."""
    ts = occurred_at or datetime.now(UTC)
    if ts.tzinfo is None:
        ts = ts.replace(tzinfo=UTC)
    resolved_date = event_date or ts.astimezone(ZoneInfo(settings.app_timezone)).date()
    entry = ActivityLog(
        event_date=resolved_date,
        occurred_at=ts,
        event_type=event_type,
        entity_type=entity_type,
        entity_id=entity_id,
        source=source,
        summary=summary[:500],
        details=details,
    )
    db.add(entry)
    return entry


# ---------------------------------------------------------------------------
# Task activity helpers
# ---------------------------------------------------------------------------


def log_task_created(db: Session, task: Task, *, source: str = "web") -> ActivityLog:
    today = today_local()
    if task.due_date is not None:
        if task.due_date == today:
            summary = f'Creato task "{task.title}" (scadenza oggi)'
        else:
            summary = f'Creato task "{task.title}" (scadenza {task.due_date.isoformat()})'
    else:
        summary = f'Creato task "{task.title}"'
    return record_activity(
        db,
        event_type="task.created",
        entity_type="task",
        entity_id=task.id,
        source=source,
        summary=summary,
        details={
            "title": task.title,
            "status": task.status,
            "priority": task.priority,
            "due_date": task.due_date.isoformat() if task.due_date else None,
        },
    )


def log_task_completed(db: Session, task: Task, *, source: str = "web") -> ActivityLog:
    return record_activity(
        db,
        event_type="task.completed",
        entity_type="task",
        entity_id=task.id,
        source=source,
        summary=f'Completato task "{task.title}"',
        details={"title": task.title},
    )


def log_task_reopened(db: Session, task: Task, *, source: str = "web") -> ActivityLog:
    return record_activity(
        db,
        event_type="task.reopened",
        entity_type="task",
        entity_id=task.id,
        source=source,
        summary=f'Riaperto task "{task.title}"',
        details={"title": task.title, "status": task.status},
    )


def log_task_postponed(
    db: Session,
    task: Task,
    old_due_date: date | None,
    new_due_date: date | None,
    *,
    source: str = "web",
) -> ActivityLog:
    if new_due_date is not None:
        summary = (
            f'Rimandato task "{task.title}" al {new_due_date.isoformat()} '
            f"({task.postpone_count}° rinvio)"
        )
    else:
        summary = f'Rimandato task "{task.title}" ({task.postpone_count}° rinvio)'
    return record_activity(
        db,
        event_type="task.postponed",
        entity_type="task",
        entity_id=task.id,
        source=source,
        summary=summary,
        details={
            "title": task.title,
            "old_due_date": old_due_date.isoformat() if old_due_date else None,
            "new_due_date": new_due_date.isoformat() if new_due_date else None,
            "postpone_count": task.postpone_count,
        },
    )


def log_task_rescheduled(
    db: Session,
    task: Task,
    old_due_date: date | None,
    new_due_date: date | None,
    *,
    source: str = "web",
) -> ActivityLog:
    if new_due_date is not None:
        summary = f'Riprogrammato task "{task.title}" al {new_due_date.isoformat()}'
    else:
        summary = f'Rimossa scadenza dal task "{task.title}"'
    return record_activity(
        db,
        event_type="task.rescheduled",
        entity_type="task",
        entity_id=task.id,
        source=source,
        summary=summary,
        details={
            "title": task.title,
            "old_due_date": old_due_date.isoformat() if old_due_date else None,
            "new_due_date": new_due_date.isoformat() if new_due_date else None,
        },
    )


def log_task_status_changed(
    db: Session,
    task: Task,
    old_status: str,
    new_status: str,
    *,
    source: str = "web",
) -> ActivityLog:
    old_label = _status_label(old_status)
    new_label = _status_label(new_status)
    summary = f'Stato task "{task.title}": {old_label} → {new_label}'
    return record_activity(
        db,
        event_type="task.status_changed",
        entity_type="task",
        entity_id=task.id,
        source=source,
        summary=summary,
        details={
            "title": task.title,
            "old_status": old_status,
            "new_status": new_status,
        },
    )


def log_task_updated(
    db: Session,
    task: Task,
    changed_fields: Sequence[str],
    *,
    source: str = "web",
) -> ActivityLog:
    return record_activity(
        db,
        event_type="task.updated",
        entity_type="task",
        entity_id=task.id,
        source=source,
        summary=f'Aggiornato task "{task.title}"',
        details={"title": task.title, "changed_fields": list(changed_fields)},
    )


def log_task_deleted(db: Session, task: Task, *, source: str = "web") -> ActivityLog:
    return record_activity(
        db,
        event_type="task.deleted",
        entity_type="task",
        entity_id=task.id,
        source=source,
        summary=f'Eliminato task "{task.title}"',
        details={"title": task.title},
    )


# ---------------------------------------------------------------------------
# Habit activity helpers
# ---------------------------------------------------------------------------


def log_habit_logged(
    db: Session,
    habit: Habit,
    log_entry: HabitLog,
    *,
    source: str = "web",
) -> ActivityLog:
    val_str = _format_number(float(log_entry.value))
    target_val = float(habit.target_value) if habit.target_value is not None else 1.0
    target_str = _format_number(target_val)
    unit_clean = (habit.unit or "").strip()
    if habit.metric_type != HabitMetricType.BOOLEAN.value and unit_clean:
        progress = f"{val_str}/{target_str} {unit_clean}"
    else:
        progress = f"{val_str}/{target_str}"
    summary = f'Registrata abitudine "{habit.title}" ({progress})'
    return record_activity(
        db,
        event_type="habit.logged",
        entity_type="habit",
        entity_id=habit.id,
        source=source,
        summary=summary,
        details={
            "title": habit.title,
            "value": float(log_entry.value),
            "target_value": target_val,
            "unit": unit_clean or None,
            "log_date": log_entry.log_date.isoformat(),
        },
    )


def log_habit_unlogged(
    db: Session,
    habit: Habit,
    *,
    log_date: date | None = None,
    source: str = "web",
) -> ActivityLog:
    return record_activity(
        db,
        event_type="habit.unlogged",
        entity_type="habit",
        entity_id=habit.id,
        source=source,
        summary=f'Annullata registrazione abitudine "{habit.title}"',
        details={
            "title": habit.title,
            "log_date": log_date.isoformat() if log_date else None,
        },
    )


def log_habit_log_deleted(
    db: Session,
    habit: Habit,
    *,
    log_date: date | None = None,
    source: str = "web",
) -> ActivityLog:
    return record_activity(
        db,
        event_type="habit.log_deleted",
        entity_type="habit",
        entity_id=habit.id,
        source=source,
        summary=f'Rimossa registrazione abitudine "{habit.title}"',
        details={
            "title": habit.title,
            "log_date": log_date.isoformat() if log_date else None,
        },
    )


def log_habit_frozen(
    db: Session,
    habit: Habit,
    *,
    freeze_date: date | None = None,
    source: str = "web",
) -> ActivityLog:
    return record_activity(
        db,
        event_type="habit.frozen",
        entity_type="habit",
        entity_id=habit.id,
        source=source,
        summary=f'Congelata streak abitudine "{habit.title}"',
        details={
            "title": habit.title,
            "freeze_date": freeze_date.isoformat() if freeze_date else None,
        },
    )


# ---------------------------------------------------------------------------
# Async post-commit Daily Note sync
# ---------------------------------------------------------------------------


def sync_today_daily_note_safe(
    target_date: date | None = None, user_id: Any = None
) -> None:
    """Safely synchronize today's Daily Note in a fresh DB session without raising."""
    today = today_local()
    target = target_date or today
    if target != today:
        return
    uid = user_id or get_active_user_id()
    if uid is None:
        return
    try:
        import app.main as app_main
        from app.services.wiki_daily import sync_daily_note

        session = app_main.SessionLocal()
        try:
            set_rls_user_context(session, uid)
            sync_daily_note(session, get_wiki_storage(uid), target)
            session.commit()
        finally:
            session.close()
    except Exception:
        logger.warning(
            "Impossibile sincronizzare la Daily Note del %s",
            target.isoformat(),
            exc_info=True,
        )


def schedule_daily_note_sync(
    background_tasks: BackgroundTasks | None,
    target_date: date | None = None,
) -> None:
    """Schedule a post-commit Daily Note sync via FastAPI BackgroundTasks or run directly."""
    uid = get_active_user_id()
    if background_tasks is not None:
        background_tasks.add_task(sync_today_daily_note_safe, target_date, uid)
    else:
        sync_today_daily_note_safe(target_date, uid)
