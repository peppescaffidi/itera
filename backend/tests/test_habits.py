from __future__ import annotations

import uuid
from datetime import date, timedelta
from pathlib import Path

import pytest
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, inspect
from sqlalchemy.orm import Session

from alembic import command
from app.api.v1 import habits as habits_api
from app.api.v1 import tasks as tasks_api
from app.models.annual_plan import AnnualPlan
from app.models.area import Area
from app.models.goal import Goal
from app.models.project import Project
from app.services import habits as habits_service
from app.services import task_completion


def _patch_today(monkeypatch: pytest.MonkeyPatch, target: date) -> None:
    monkeypatch.setattr(habits_service, "today_local", lambda: target)
    monkeypatch.setattr(habits_api, "today_local", lambda: target)
    monkeypatch.setattr(task_completion, "today_local", lambda: target)
    monkeypatch.setattr(tasks_api, "_today_local", lambda: target)


def test_habit_crud_and_validation(client: TestClient, db_session: Session) -> None:
    # Missing target_weekdays for weekdays cadence -> 422
    resp = client.post(
        "/api/v1/habits",
        json={"title": "Gym", "cadence_type": "weekdays"},
    )
    assert resp.status_code == 422

    # Invalid target_value for at_least -> 422
    resp = client.post(
        "/api/v1/habits",
        json={"title": "Water", "direction": "at_least", "target_value": 0},
    )
    assert resp.status_code == 422

    # Negative target_value for at_most -> 422
    resp = client.post(
        "/api/v1/habits",
        json={"title": "Sugar", "direction": "at_most", "target_value": -1},
    )
    assert resp.status_code == 422

    # 404 on non-existent area/goal/project
    missing_id = str(uuid.uuid4())
    assert (
        client.post("/api/v1/habits", json={"title": "Read", "area_id": missing_id}).status_code
        == 404
    )
    assert (
        client.post("/api/v1/habits", json={"title": "Read", "goal_id": missing_id}).status_code
        == 404
    )
    assert (
        client.post(
            "/api/v1/habits", json={"title": "Read", "linked_project_id": missing_id}
        ).status_code
        == 404
    )

    area = db_session.query(Area).first()
    assert area is not None
    plan = AnnualPlan(year=2026)
    db_session.add(plan)
    db_session.flush()
    project = Project(area_id=area.id, name="Fitness")
    goal = Goal(annual_plan_id=plan.id, area_id=area.id, title="Run 10k")
    db_session.add_all([project, goal])
    db_session.commit()

    # Create valid habit
    create_resp = client.post(
        "/api/v1/habits",
        json={
            "title": "Meditate",
            "description": "10 minutes morning",
            "icon": "brain",
            "color": "#6366f1",
            "cadence_type": "daily",
            "metric_type": "boolean",
            "direction": "at_least",
            "target_value": 1,
            "linked_project_id": str(project.id),
            "goal_id": str(goal.id),
        },
    )
    assert create_resp.status_code == 201
    habit = create_resp.json()
    habit_id = habit["id"]
    assert habit["area_id"] == str(area.id)
    assert habit["area_name"] == area.name
    assert habit["linked_project_name"] == "Fitness"
    assert habit["goal_title"] == "Run 10k"
    assert habit["status"] == "active"

    # Partial update to weekdays without target_weekdays -> 422
    assert (
        client.patch(f"/api/v1/habits/{habit_id}", json={"cadence_type": "weekdays"}).status_code
        == 422
    )

    # Valid update
    patch_resp = client.patch(
        f"/api/v1/habits/{habit_id}",
        json={"cadence_type": "weekdays", "target_weekdays": [4, 0, 2, 0]},
    )
    assert patch_resp.status_code == 200
    assert patch_resp.json()["target_weekdays"] == [0, 2, 4]

    # Detail endpoint
    detail_resp = client.get(f"/api/v1/habits/{habit_id}")
    assert detail_resp.status_code == 200
    assert detail_resp.json()["id"] == habit_id
    assert detail_resp.json()["linked_tasks"] == []
    assert detail_resp.json()["recent_logs"] == []

    # Archive & list filtering
    client.patch(f"/api/v1/habits/{habit_id}", json={"status": "archived"})
    assert client.get("/api/v1/habits").json() == []
    assert len(client.get("/api/v1/habits?include_archived=true").json()) == 1

    # Delete
    assert client.delete(f"/api/v1/habits/{habit_id}").status_code == 204
    assert client.get(f"/api/v1/habits/{habit_id}").status_code == 404


def test_daily_boolean_streaks_grace_period_and_uncheck(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    today = date(2026, 12, 19)
    _patch_today(monkeypatch, today)

    habit = client.post(
        "/api/v1/habits",
        json={
            "title": "Read 20 pages",
            "start_date": (today - timedelta(days=4)).isoformat(),
        },
    ).json()
    hid = habit["id"]

    # Log days -4, -3, -2, -1 (leave today pending -> morning grace period!)
    for offset in [4, 3, 2, 1]:
        d = (today - timedelta(days=offset)).isoformat()
        r = client.post(f"/api/v1/habits/{hid}/logs", json={"log_date": d, "value": 1})
        assert r.status_code == 201

    fetched = client.get(f"/api/v1/habits/{hid}").json()
    assert fetched["today_status"] == "pending"
    assert fetched["current_streak"] == 4
    assert fetched["best_streak"] == 4
    assert fetched["adherence_30d"] == 100.0
    assert fetched["streak_unit"] == "days"

    # Today summary should count this streak as at_risk
    today_summary = client.get("/api/v1/habits/today").json()
    assert today_summary["due_today_count"] == 1
    assert today_summary["completed_today_count"] == 0
    assert today_summary["at_risk_streak_count"] == 1

    # Check in today -> streak becomes 5
    res = client.post(f"/api/v1/habits/{hid}/logs", json={"mode": "set", "value": 1}).json()
    assert res["habit"]["today_status"] == "completed"
    assert res["habit"]["current_streak"] == 5
    assert res["habit"]["best_streak"] == 5

    # Uncheck today (mode="set", value=0) -> deletes manual log, back to pending & streak 4
    uncheck = client.post(f"/api/v1/habits/{hid}/logs", json={"mode": "set", "value": 0}).json()
    assert uncheck["log"] is None
    assert uncheck["habit"]["today_status"] == "pending"
    assert uncheck["habit"]["current_streak"] == 4


def test_weekdays_cadence_rest_days_preserve_streak(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    # 2026-12-19 is Saturday (weekday 5). Schedule Mon/Wed/Fri (0, 2, 4).
    today = date(2026, 12, 19)
    _patch_today(monkeypatch, today)

    habit = client.post(
        "/api/v1/habits",
        json={
            "title": "Strength Training",
            "cadence_type": "weekdays",
            "target_weekdays": [0, 2, 4],
            "start_date": "2026-12-14",  # Monday
        },
    ).json()
    hid = habit["id"]

    # Log Mon (14), Wed (16), Fri (18). Tue (15), Thu (17), Sat (19) are rest days.
    for d in ["2026-12-14", "2026-12-16", "2026-12-18"]:
        client.post(f"/api/v1/habits/{hid}/logs", json={"log_date": d, "value": 1})

    fetched = client.get(f"/api/v1/habits/{hid}").json()
    assert fetched["today_status"] == "rest"
    assert fetched["current_streak"] == 3
    assert fetched["best_streak"] == 3
    assert fetched["adherence_30d"] == 100.0


def test_weekly_cadence_and_history_cells(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    # 2026-12-16 is Wednesday of current week (Mon 2026-12-14 .. Sun 2026-12-20)
    today = date(2026, 12, 16)
    _patch_today(monkeypatch, today)

    habit = client.post(
        "/api/v1/habits",
        json={
            "title": "Workout 3x/week",
            "cadence_type": "weekly",
            "metric_type": "count",
            "target_value": 3,
            "unit": "sessions",
            "start_date": "2026-11-30",  # Monday 2 weeks ago
        },
    ).json()
    hid = habit["id"]

    # Week 1 (Nov 30..Dec 6): 3 sessions -> completed
    for d in ["2026-11-30", "2026-12-02", "2026-12-05"]:
        client.post(f"/api/v1/habits/{hid}/logs", json={"log_date": d, "value": 1})
    # Week 2 (Dec 7..Dec 13): 3 sessions -> completed
    for d in ["2026-12-07", "2026-12-09", "2026-12-12"]:
        client.post(f"/api/v1/habits/{hid}/logs", json={"log_date": d, "value": 1})
    # Current week (Dec 14..Dec 20): 1 session on Dec 15 -> in_progress, streak still 2 weeks!
    client.post(f"/api/v1/habits/{hid}/logs", json={"log_date": "2026-12-15", "value": 1})

    fetched = client.get(f"/api/v1/habits/{hid}").json()
    assert fetched["streak_unit"] == "weeks"
    assert fetched["current_period_status"] == "in_progress"
    assert fetched["current_period_value"] == 1.0
    assert fetched["current_streak"] == 2
    assert fetched["best_streak"] == 2

    # History endpoint
    hist = client.get(
        f"/api/v1/habits/{hid}/logs?start_date=2026-11-30&end_date=2026-12-16"
    ).json()
    assert len(hist["cells"]) == 17
    cell_map = {c["date"]: c for c in hist["cells"]}
    assert cell_map["2026-12-01"]["status"] == "rest"  # unlogged day in completed week
    assert cell_map["2026-11-30"]["status"] == "completed"
    assert cell_map["2026-12-15"]["status"] == "completed"
    assert cell_map["2026-12-16"]["status"] == "pending"


def test_quantitative_apple_health_idempotent_upsert(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    today = date(2026, 12, 19)
    _patch_today(monkeypatch, today)

    habit = client.post(
        "/api/v1/habits",
        json={
            "title": "Sleep 7.5h+",
            "metric_type": "quantity",
            "direction": "at_least",
            "target_value": 7.5,
            "unit": "h",
            "health_metric_key": "sleep_hours",
            "start_date": today.isoformat(),
        },
    ).json()
    hid = habit["id"]

    # First Apple Health sync: 6.5h (partial)
    r1 = client.post(
        f"/api/v1/habits/{hid}/logs",
        json={
            "log_date": today.isoformat(),
            "value": 6.5,
            "source": "apple_health",
            "external_id": "hk-sleep-2026-12-19",
        },
    ).json()
    assert r1["habit"]["today_status"] == "partial"
    assert r1["habit"]["today_value"] == 6.5
    log_id = r1["log"]["id"]

    # Idempotent update with same external_id -> updates same log row to 8.0h
    r2 = client.post(
        f"/api/v1/habits/{hid}/logs",
        json={
            "log_date": today.isoformat(),
            "value": 8.0,
            "source": "apple_health",
            "external_id": "hk-sleep-2026-12-19",
        },
    ).json()
    assert r2["log"]["id"] == log_id
    assert r2["habit"]["today_status"] == "completed"
    assert r2["habit"]["today_value"] == 8.0
    assert r2["habit"]["current_streak"] == 1


def test_limit_at_most_habit_semantics(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    today = date(2026, 12, 19)
    _patch_today(monkeypatch, today)

    habit = client.post(
        "/api/v1/habits",
        json={
            "title": "Max 1 coffee",
            "metric_type": "count",
            "direction": "at_most",
            "target_value": 1,
            "unit": "cups",
            "start_date": (today - timedelta(days=3)).isoformat(),
        },
    ).json()
    hid = habit["id"]

    # Day -3: explicitly confirmed 0 -> completed
    client.post(
        f"/api/v1/habits/{hid}/logs",
        json={"log_date": (today - timedelta(days=3)).isoformat(), "mode": "set", "value": 0},
    )
    # Day -2: 1 <= 1 -> completed
    client.post(
        f"/api/v1/habits/{hid}/logs",
        json={"log_date": (today - timedelta(days=2)).isoformat(), "mode": "set", "value": 1},
    )
    # Day -1: no log -> missed!
    # Today: 0 -> completed
    res = client.post(
        f"/api/v1/habits/{hid}/logs",
        json={"log_date": today.isoformat(), "mode": "set", "value": 0},
    ).json()
    assert res["habit"]["today_status"] == "completed"
    assert res["habit"]["current_streak"] == 1
    assert res["habit"]["best_streak"] == 2
    assert res["habit"]["can_freeze_previous_period"] is True
    assert res["habit"]["previous_missed_date"] == (today - timedelta(days=1)).isoformat()

    # Exceed limit today (2 > 1) -> exceeded, streak drops to 0
    exceeded = client.post(
        f"/api/v1/habits/{hid}/logs",
        json={"log_date": today.isoformat(), "mode": "set", "value": 2},
    ).json()
    assert exceeded["habit"]["today_status"] == "exceeded"
    assert exceeded["habit"]["current_streak"] == 0


def test_pause_resume_and_streak_freeze(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    start = date(2026, 12, 10)
    _patch_today(monkeypatch, date(2026, 12, 15))

    habit = client.post(
        "/api/v1/habits",
        json={
            "title": "Journal",
            "freeze_allowance_per_month": 1,
            "start_date": start.isoformat(),
        },
    ).json()
    hid = habit["id"]

    # Log Dec 10, 11
    for d in ["2026-12-10", "2026-12-11"]:
        client.post(f"/api/v1/habits/{hid}/logs", json={"log_date": d, "value": 1})

    # Pause on Dec 12..13, resume on Dec 14
    _patch_today(monkeypatch, date(2026, 12, 12))
    paused = client.patch(f"/api/v1/habits/{hid}", json={"status": "paused"}).json()
    assert paused["paused_intervals"] == [{"start": "2026-12-12", "end": None}]

    _patch_today(monkeypatch, date(2026, 12, 14))
    resumed = client.patch(f"/api/v1/habits/{hid}", json={"status": "active"}).json()
    assert resumed["paused_intervals"] == [{"start": "2026-12-12", "end": "2026-12-13"}]

    # Dec 14 missed, Dec 15 completed
    _patch_today(monkeypatch, date(2026, 12, 15))
    client.post(f"/api/v1/habits/{hid}/logs", json={"log_date": "2026-12-15", "value": 1})

    before_freeze = client.get(f"/api/v1/habits/{hid}").json()
    assert before_freeze["current_streak"] == 1
    assert before_freeze["can_freeze_previous_period"] is True
    assert before_freeze["previous_missed_date"] == "2026-12-14"

    # Freeze Dec 14 -> bridges streak across Dec 10, 11, (paused 12-13), (frozen 14), 15 = 3!
    freeze_res = client.post(
        f"/api/v1/habits/{hid}/freeze",
        json={"log_date": "2026-12-14", "note": "Sick day"},
    )
    assert freeze_res.status_code == 201
    after_freeze = freeze_res.json()["habit"]
    assert after_freeze["current_streak"] == 3
    assert after_freeze["freezes_used_this_month"] == 1
    assert after_freeze["can_freeze_previous_period"] is False

    # Freezing Dec 14 again -> 422 (allowance exhausted)
    exhausted = client.post(
        f"/api/v1/habits/{hid}/freeze",
        json={"log_date": "2026-12-14"},
    )
    assert exhausted.status_code == 422


def test_task_habit_bidirectional_sync_and_no_double_counting(
    client: TestClient, db_session: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    today = date(2026, 12, 19)
    _patch_today(monkeypatch, today)

    area = db_session.query(Area).first()
    assert area is not None
    sport_project = Project(area_id=area.id, name="Sport")
    db_session.add(sport_project)
    db_session.flush()
    padel_subproject = Project(area_id=area.id, parent_id=sport_project.id, name="Padel")
    db_session.add(padel_subproject)
    db_session.commit()

    # 1. Weekly habit linked to Sport project (3x/week)
    weekly_habit = client.post(
        "/api/v1/habits",
        json={
            "title": "Sport 3x/week",
            "cadence_type": "weekly",
            "metric_type": "count",
            "target_value": 3,
            "linked_project_id": str(sport_project.id),
            "start_date": "2026-12-14",
        },
    ).json()
    wh_id = weekly_habit["id"]

    # Create 3 tasks: 2 in Sport, 1 in Padel subproject, and one ALSO directly linked to habit_id
    t1 = client.post(
        "/api/v1/tasks",
        json={"title": "Palestra", "project_id": str(sport_project.id)},
    ).json()
    t2 = client.post(
        "/api/v1/tasks",
        json={"title": "Nuoto", "project_id": str(sport_project.id), "habit_id": wh_id},
    ).json()
    t3 = client.post(
        "/api/v1/tasks",
        json={"title": "Padel", "project_id": str(padel_subproject.id)},
    ).json()

    # Complete t1 via /complete, t2 via /complete (no double count!), t3 via PATCH status="done"
    client.post(f"/api/v1/tasks/{t1['id']}/complete")
    client.post(f"/api/v1/tasks/{t2['id']}/complete")
    client.patch(f"/api/v1/tasks/{t3['id']}", json={"status": "done"})

    wh_after = client.get(f"/api/v1/habits/{wh_id}").json()
    assert wh_after["current_period_value"] == 3.0
    assert wh_after["current_period_status"] == "completed"
    assert wh_after["current_streak"] == 1
    assert wh_after["today_has_task_log"] is True

    # Reopen t3 via PATCH status="active" -> drops to 2/3
    client.patch(f"/api/v1/tasks/{t3['id']}", json={"status": "active"})
    wh_reopen = client.get(f"/api/v1/habits/{wh_id}").json()
    assert wh_reopen["current_period_value"] == 2.0
    assert wh_reopen["current_period_status"] == "in_progress"

    # 2. Daily habit + create-task endpoint + recurring inheritance
    daily_habit = client.post(
        "/api/v1/habits",
        json={"title": "Take vitamins", "cadence_type": "daily", "area_id": str(area.id)},
    ).json()
    dh_id = daily_habit["id"]

    created_task_resp = client.post(
        f"/api/v1/habits/{dh_id}/create-task",
        json={"priority": 2, "estimated_minutes": 5},
    )
    assert created_task_resp.status_code == 201
    created_task = created_task_resp.json()
    assert created_task["habit_id"] == dh_id
    assert created_task["habit_title"] == "Take vitamins"
    assert created_task["recurrence_rule"]["frequency"] == "daily"

    # Filter tasks by habit_id
    filtered_tasks = client.get(f"/api/v1/tasks?habit_id={dh_id}").json()
    assert len(filtered_tasks) == 1

    # Complete recurring task -> logs habit AND spawns next occurrence with habit_id
    done_resp = client.post(f"/api/v1/tasks/{created_task['id']}/complete")
    assert done_resp.status_code == 200
    dh_after = client.get(f"/api/v1/habits/{dh_id}").json()
    assert dh_after["today_status"] == "completed"
    assert dh_after["current_streak"] == 1

    next_tasks = client.get(f"/api/v1/tasks?habit_id={dh_id}").json()
    assert len(next_tasks) == 1
    assert next_tasks[0]["id"] != created_task["id"]
    assert next_tasks[0]["habit_id"] == dh_id

    # Reopen completed task -> removes habit log
    client.post(f"/api/v1/tasks/{created_task['id']}/complete")
    dh_reopened = client.get(f"/api/v1/habits/{dh_id}").json()
    assert dh_reopened["today_status"] == "pending"
    assert dh_reopened["current_streak"] == 0


def test_alembic_upgrade_and_downgrade_habit_tracker(tmp_path: Path) -> None:
    db_path = tmp_path / "alembic_habits.db"
    db_url = f"sqlite:///{db_path}"
    alembic_ini = Path(__file__).resolve().parents[1] / "alembic.ini"
    cfg = Config(str(alembic_ini))
    cfg.set_main_option("sqlalchemy.url", db_url)

    command.upgrade(cfg, "head")
    engine = create_engine(db_url)
    try:
        inspector = inspect(engine)
        tables = set(inspector.get_table_names())
        assert "habits" in tables
        assert "habit_logs" in tables
        task_cols = {c["name"] for c in inspector.get_columns("tasks")}
        assert "habit_id" in task_cols
    finally:
        engine.dispose()

    command.downgrade(cfg, "0008_podcast_sync_media")
    engine2 = create_engine(db_url)
    try:
        inspector2 = inspect(engine2)
        tables2 = set(inspector2.get_table_names())
        assert "habits" not in tables2
        assert "habit_logs" not in tables2
        task_cols2 = {c["name"] for c in inspector2.get_columns("tasks")}
        assert "habit_id" not in task_cols2
    finally:
        engine2.dispose()


def test_review_regressions_pause_archive_freeze_and_set_with_task_log(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    day1 = date(2026, 6, 10)
    day2 = date(2026, 6, 12)
    _patch_today(monkeypatch, day1)

    # 1. paused -> archived -> active closes open paused_interval
    h = client.post(
        "/api/v1/habits",
        json={"title": "Meditazione", "start_date": "2026-06-08"},
    ).json()
    hid = h["id"]
    client.patch(f"/api/v1/habits/{hid}", json={"status": "paused"})
    _patch_today(monkeypatch, day2)
    client.patch(f"/api/v1/habits/{hid}", json={"status": "archived"})
    reactivated = client.patch(f"/api/v1/habits/{hid}", json={"status": "active"}).json()
    assert reactivated["status"] == "active"
    assert reactivated["today_status"] == "pending"
    assert all(iv["end"] is not None for iv in reactivated["paused_intervals"])

    # 2. freeze rejects pre-start_date, rest day, and exceeded limit day
    bad_pre_start = client.post(
        f"/api/v1/habits/{hid}/freeze",
        json={"log_date": "2026-06-01"},
    )
    assert bad_pre_start.status_code == 422

    limit_h = client.post(
        "/api/v1/habits",
        json={
            "title": "Max 1 caffe",
            "metric_type": "count",
            "direction": "at_most",
            "target_value": 1,
            "start_date": "2026-06-10",
        },
    ).json()
    client.post(
        f"/api/v1/habits/{limit_h['id']}/logs",
        json={"log_date": "2026-06-11", "mode": "set", "value": 3},
    )
    bad_exceeded_freeze = client.post(
        f"/api/v1/habits/{limit_h['id']}/freeze",
        json={"log_date": "2026-06-11"},
    )
    assert bad_exceeded_freeze.status_code == 422

    # 3. mode="set" accounts for existing task logs on the same day
    reading = client.post(
        "/api/v1/habits",
        json={
            "title": "Leggere 30 min",
            "metric_type": "quantity",
            "direction": "at_least",
            "target_value": 30,
            "unit": "min",
            "start_date": "2026-06-12",
        },
    ).json()
    t = client.post(
        "/api/v1/tasks",
        json={
            "title": "Capitolo libro",
            "habit_id": reading["id"],
            "estimated_minutes": 15,
            "due_date": "2026-06-12",
        },
    ).json()
    client.post(f"/api/v1/tasks/{t['id']}/complete")
    # Task logged 15 min; setting daily total to 30 min adds 15 min manual (total = 30, not 45)
    res = client.post(
        f"/api/v1/habits/{reading['id']}/logs",
        json={"log_date": "2026-06-12", "mode": "set", "value": 30},
    )
    assert res.status_code == 201
    assert res.json()["habit"]["today_value"] == 30.0
    assert res.json()["habit"]["today_status"] == "completed"
