from __future__ import annotations

import uuid
from datetime import date, timedelta
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

import app.main as app_main
from app.core.config import settings
from app.core.database import get_current_user_id
from app.mcp import server as mcp_srv
from app.models.habit import Habit, HabitCadence, HabitDirection, HabitLog, HabitMetricType
from app.models.leisure import LeisureCategory, LeisureItem, LeisureStatus
from app.models.task import Task, TaskStatus
from app.models.wiki import ActivityLog
from app.services import activity_logger
from app.services.task_completion import today_local
from app.services.wiki_daily import daily_note_path


def _read_today_daily(client: TestClient) -> str:
    today = today_local()
    resp = client.get("/api/v1/wiki/notes", params={"path": daily_note_path(today)})
    assert resp.status_code == 200
    return resp.json()["content"]


def test_task_and_habit_formatters(db_session: Session) -> None:
    today = today_local()
    tomorrow = today + timedelta(days=1)

    task = Task(
        title="Scrivere report",
        status=TaskStatus.ACTIVE.value,
        priority=2,
        due_date=today,
        postpone_count=1,
    )
    db_session.add(task)
    db_session.flush()

    created_today = activity_logger.log_task_created(db_session, task, source="web")
    assert created_today.summary == 'Creato task "Scrivere report" (scadenza oggi)'
    assert created_today.event_type == "task.created"
    assert created_today.source == "web"

    task.due_date = tomorrow
    created_future = activity_logger.log_task_created(db_session, task, source="web")
    assert (
        created_future.summary
        == f'Creato task "Scrivere report" (scadenza {tomorrow.isoformat()})'
    )

    task.due_date = None
    created_no_due = activity_logger.log_task_created(db_session, task, source="web")
    assert created_no_due.summary == 'Creato task "Scrivere report"'

    completed = activity_logger.log_task_completed(db_session, task, source="web")
    assert completed.summary == 'Completato task "Scrivere report"'

    reopened = activity_logger.log_task_reopened(db_session, task, source="wiki")
    assert reopened.summary == 'Riaperto task "Scrivere report"'
    assert reopened.source == "wiki"

    task.postpone_count = 2
    postponed = activity_logger.log_task_postponed(
        db_session, task, today, tomorrow, source="web"
    )
    assert (
        postponed.summary
        == f'Rimandato task "Scrivere report" al {tomorrow.isoformat()} (2° rinvio)'
    )
    assert postponed.details["old_due_date"] == today.isoformat()
    assert postponed.details["new_due_date"] == tomorrow.isoformat()

    rescheduled = activity_logger.log_task_rescheduled(
        db_session, task, tomorrow, today, source="web"
    )
    assert rescheduled.summary == f'Riprogrammato task "Scrivere report" al {today.isoformat()}'

    cleared = activity_logger.log_task_rescheduled(db_session, task, today, None, source="web")
    assert cleared.summary == 'Rimossa scadenza dal task "Scrivere report"'

    status_changed = activity_logger.log_task_status_changed(
        db_session, task, "inbox", "waiting_for", source="web"
    )
    assert "In arrivo" in status_changed.summary
    assert "In attesa" in status_changed.summary

    updated = activity_logger.log_task_updated(db_session, task, ["priority"], source="web")
    assert updated.summary == 'Aggiornato task "Scrivere report"'

    deleted = activity_logger.log_task_deleted(db_session, task, source="web")
    assert deleted.summary == 'Eliminato task "Scrivere report"'

    # Habit formatters
    bool_habit = Habit(
        title="Meditazione",
        cadence_type=HabitCadence.DAILY.value,
        metric_type=HabitMetricType.BOOLEAN.value,
        direction=HabitDirection.AT_LEAST.value,
        target_value=1.0,
        start_date=today,
    )
    quant_habit = Habit(
        title="Bere acqua",
        cadence_type=HabitCadence.DAILY.value,
        metric_type=HabitMetricType.QUANTITY.value,
        direction=HabitDirection.AT_LEAST.value,
        target_value=2.5,
        unit="L",
        start_date=today,
    )
    db_session.add_all([bool_habit, quant_habit])
    db_session.flush()

    bool_log = HabitLog(habit_id=bool_habit.id, log_date=today, value=1.0, source="manual")
    quant_log = HabitLog(habit_id=quant_habit.id, log_date=today, value=2.0, source="manual")
    db_session.add_all([bool_log, quant_log])
    db_session.flush()

    h_bool = activity_logger.log_habit_logged(db_session, bool_habit, bool_log, source="web")
    assert h_bool.summary == 'Registrata abitudine "Meditazione" (1/1)'

    h_quant = activity_logger.log_habit_logged(db_session, quant_habit, quant_log, source="web")
    assert h_quant.summary == 'Registrata abitudine "Bere acqua" (2/2.5 L)'

    h_unlog = activity_logger.log_habit_unlogged(db_session, bool_habit, log_date=today)
    assert h_unlog.summary == 'Annullata registrazione abitudine "Meditazione"'

    h_del = activity_logger.log_habit_log_deleted(db_session, quant_habit, log_date=today)
    assert h_del.summary == 'Rimossa registrazione abitudine "Bere acqua"'

    h_freeze = activity_logger.log_habit_frozen(db_session, bool_habit, freeze_date=today)
    assert h_freeze.summary == 'Congelata streak abitudine "Meditazione"'

    db_session.commit()
    total = db_session.scalars(select(ActivityLog)).all()
    assert len(total) == 16


def test_task_rest_mutations_log_and_preserve_personal_notes(
    client: TestClient, db_session: Session
) -> None:
    today = today_local()
    tomorrow = today + timedelta(days=1)
    path = daily_note_path(today)

    # Seed daily note with personal notes
    initial = _read_today_daily(client)
    updated_initial = initial.replace(
        "### Note personali",
        "### Note personali\nRiflessione importante da preservare",
    )
    save_resp = client.put(
        "/api/v1/wiki/notes",
        json={"path": path, "content": updated_initial},
    )
    assert save_resp.status_code == 200

    # Create
    create_resp = client.post(
        "/api/v1/tasks",
        json={"title": "Comprare latte", "due_date": today.isoformat(), "priority": 2},
    )
    assert create_resp.status_code == 201
    task_id = create_resp.json()["id"]

    # Quick-add
    qa_resp = client.post("/api/v1/tasks/quick-add", json={"text": "Chiamare Marco oggi p1"})
    assert qa_resp.status_code == 201

    # Postpone
    postpone_resp = client.patch(
        f"/api/v1/tasks/{task_id}",
        json={"due_date": tomorrow.isoformat()},
    )
    assert postpone_resp.status_code == 200

    # Complete & Reopen
    comp_resp = client.post(f"/api/v1/tasks/{task_id}/complete")
    assert comp_resp.status_code == 200
    reopen_resp = client.post(f"/api/v1/tasks/{task_id}/complete")
    assert reopen_resp.status_code == 200

    # Delete
    del_resp = client.delete(f"/api/v1/tasks/{task_id}")
    assert del_resp.status_code == 204

    logs = db_session.scalars(select(ActivityLog).order_by(ActivityLog.occurred_at.asc())).all()
    event_types = [log.event_type for log in logs]
    assert "task.created" in event_types
    assert "task.postponed" in event_types
    assert "task.completed" in event_types
    assert "task.reopened" in event_types
    assert "task.deleted" in event_types

    daily_content = _read_today_daily(client)
    assert "Riflessione importante da preservare" in daily_content
    assert 'Creato task "Comprare latte"' in daily_content
    assert 'Rimandato task "Comprare latte"' in daily_content
    assert 'Completato task "Comprare latte"' in daily_content
    assert 'Riaperto task "Comprare latte"' in daily_content
    assert 'Eliminato task "Comprare latte"' in daily_content


def test_habit_rest_mutations_log_and_sync_daily_note(
    client: TestClient, db_session: Session
) -> None:
    today = today_local()
    yesterday = today - timedelta(days=1)

    habit_resp = client.post(
        "/api/v1/habits",
        json={
            "title": "Corsa",
            "cadence_type": "daily",
            "metric_type": "quantity",
            "direction": "at_least",
            "target_value": 5,
            "unit": "km",
            "start_date": (today - timedelta(days=5)).isoformat(),
        },
    )
    assert habit_resp.status_code == 201
    habit_id = habit_resp.json()["id"]

    # Log quantitative
    log_resp = client.post(
        f"/api/v1/habits/{habit_id}/logs",
        json={"value": 3, "mode": "set", "log_date": today.isoformat()},
    )
    assert log_resp.status_code == 201
    log_id = log_resp.json()["log"]["id"]

    # Delete log
    del_resp = client.delete(f"/api/v1/habits/{habit_id}/logs/{log_id}")
    assert del_resp.status_code == 204

    # Freeze yesterday
    freeze_resp = client.post(
        f"/api/v1/habits/{habit_id}/freeze",
        json={"log_date": yesterday.isoformat()},
    )
    assert freeze_resp.status_code == 201

    logs = db_session.scalars(select(ActivityLog).order_by(ActivityLog.occurred_at.asc())).all()
    event_types = [log.event_type for log in logs]
    assert "habit.logged" in event_types
    assert "habit.log_deleted" in event_types
    assert "habit.frozen" in event_types

    daily_content = _read_today_daily(client)
    assert 'Registrata abitudine "Corsa" (3/5 km)' in daily_content
    assert 'Rimossa registrazione abitudine "Corsa"' in daily_content
    assert 'Congelata streak abitudine "Corsa"' in daily_content


def test_mcp_mutations_record_mcp_source_and_sync_daily_note(
    db_session: Session, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setattr(settings, "wiki_storage_backend", "local")
    monkeypatch.setattr(settings, "wiki_local_dir", str(tmp_path / "wiki"))

    from contextlib import contextmanager

    @contextmanager
    def _fake_mcp_session():
        yield db_session

    monkeypatch.setattr(mcp_srv, "mcp_db_session", _fake_mcp_session)
    monkeypatch.setattr(mcp_srv, "require_write_access", lambda: None)

    today = today_local()
    created = mcp_srv.create_task(title="MCP Task", due_date=today.isoformat())
    task_id = created["id"]
    mcp_srv.complete_task(task_id)

    habit = Habit(
        title="Lettura serale",
        cadence_type=HabitCadence.DAILY.value,
        metric_type=HabitMetricType.BOOLEAN.value,
        direction=HabitDirection.AT_LEAST.value,
        target_value=1.0,
        start_date=today - timedelta(days=3),
    )
    db_session.add(habit)
    db_session.flush()
    leisure = LeisureItem(
        title="Dune",
        category=LeisureCategory.BOOK.value,
        status=LeisureStatus.TO_CONSUME.value,
    )
    db_session.add(leisure)
    db_session.commit()

    mcp_srv.log_habit(str(habit.id), value=1.0, log_date=today.isoformat(), mode="set")
    mcp_srv.promote_leisure_to_task(str(leisure.id))

    logs = db_session.scalars(select(ActivityLog).order_by(ActivityLog.occurred_at.asc())).all()
    assert len(logs) >= 4
    assert all(log.source == "mcp" for log in logs)
    summaries = "\n".join(log.summary for log in logs)
    assert 'Creato task "MCP Task"' in summaries
    assert 'Completato task "MCP Task"' in summaries
    assert 'Registrata abitudine "Lettura serale" (1/1)' in summaries
    assert 'Creato task "Dune"' in summaries

    daily_file = (
        tmp_path
        / "wiki"
        / "users"
        / str(get_current_user_id(db_session))
        / daily_note_path(today)
    )
    assert daily_file.is_file()
    daily_text = daily_file.read_text(encoding="utf-8")
    assert 'Completato task "MCP Task"' in daily_text
    assert 'Registrata abitudine "Lettura serale" (1/1)' in daily_text


def test_wiki_daily_checkbox_toggle_logs_wiki_source(
    client: TestClient, db_session: Session
) -> None:
    today = today_local()
    task = Task(
        title="Leggere articolo",
        status=TaskStatus.ACTIVE.value,
        priority=3,
        due_date=today,
    )
    db_session.add(task)
    db_session.commit()

    content = _read_today_daily(client)
    target_line = f"- [ ] Leggere articolo <!-- task:{task.id} -->"
    assert target_line in content

    # Check the task in the wiki daily note
    checked_content = content.replace(
        target_line, f"- [x] Leggere articolo <!-- task:{task.id} -->"
    )
    resp = client.put(
        "/api/v1/wiki/notes",
        json={"path": daily_note_path(today), "content": checked_content},
    )
    assert resp.status_code == 200
    returned_content = resp.json()["content"]
    assert 'Completato task "Leggere articolo"' in returned_content

    log = db_session.scalar(
        select(ActivityLog).where(
            ActivityLog.entity_id == task.id, ActivityLog.event_type == "task.completed"
        )
    )
    assert log is not None
    assert log.source == "wiki"

    # Uncheck to reopen
    reopen_md = returned_content.replace(
        f"- [x] Leggere articolo <!-- task:{task.id} -->", target_line
    )
    resp2 = client.put(
        "/api/v1/wiki/notes",
        json={"path": daily_note_path(today), "content": reopen_md},
    )
    assert resp2.status_code == 200
    assert 'Riaperto task "Leggere articolo"' in resp2.json()["content"]

    reopen_log = db_session.scalar(
        select(ActivityLog).where(
            ActivityLog.entity_id == task.id, ActivityLog.event_type == "task.reopened"
        )
    )
    assert reopen_log is not None
    assert reopen_log.source == "wiki"


def test_storage_failure_during_sync_does_not_break_api_mutation(
    client: TestClient, db_session: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    class _BrokenStorage:
        def folder_exists(self, _folder_path: str) -> bool:
            raise RuntimeError("Simulated GCS outage")

    with monkeypatch.context() as m:
        m.setattr(activity_logger, "get_wiki_storage", lambda: _BrokenStorage())

        resp = client.post(
            "/api/v1/tasks",
            json={"title": "Resilient task", "due_date": today_local().isoformat()},
        )
        assert resp.status_code == 201
        task_id = uuid.UUID(resp.json()["id"])

    # ActivityLog was STILL persisted atomically in DB
    log = db_session.scalar(
        select(ActivityLog).where(
            ActivityLog.entity_id == task_id, ActivityLog.event_type == "task.created"
        )
    )
    assert log is not None
    assert log.summary == 'Creato task "Resilient task" (scadenza oggi)'

    # Once storage recovers, reading today's daily note reconciles the log entry
    assert app_main.SessionLocal is not None
    reconciled_content = _read_today_daily(client)
    assert 'Creato task "Resilient task" (scadenza oggi)' in reconciled_content


def test_sync_today_daily_note_safe_skips_past_dates(monkeypatch: pytest.MonkeyPatch) -> None:
    called = False

    def _boom():
        nonlocal called
        called = True
        raise AssertionError("Should not access storage for past dates")

    monkeypatch.setattr(activity_logger, "get_wiki_storage", _boom)
    yesterday: date = today_local() - timedelta(days=1)
    activity_logger.sync_today_daily_note_safe(yesterday)
    assert not called
