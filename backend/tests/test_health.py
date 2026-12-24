from __future__ import annotations

from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import pytest
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, inspect
from sqlalchemy.orm import Session

from alembic import command
from app.api.v1 import habits as habits_api
from app.api.v1 import tasks as tasks_api
from app.models.area import Area
from app.models.habit import (
    Habit,
    HabitCadence,
    HabitDirection,
    HabitLog,
    HabitLogSource,
    HabitMetricType,
)
from app.models.health import HealthSleepNight, HealthWorkout
from app.models.project import Project
from app.models.task import Task, TaskStatus
from app.services import habits as habits_service
from app.services import health as health_service
from app.services import task_completion


def _patch_today(monkeypatch: pytest.MonkeyPatch, target: date) -> None:
    monkeypatch.setattr(habits_service, "today_local", lambda: target)
    monkeypatch.setattr(habits_api, "today_local", lambda: target)
    monkeypatch.setattr(health_service, "today_local", lambda: target)
    monkeypatch.setattr(task_completion, "today_local", lambda: target)
    monkeypatch.setattr(tasks_api, "_today_local", lambda: target)


def test_alembic_0010_apple_health_migration(tmp_path: Path) -> None:
    db_path = tmp_path / "alembic_health.db"
    backend_dir = Path(__file__).resolve().parents[1]
    cfg = Config(str(backend_dir / "alembic.ini"))
    cfg.set_main_option("script_location", str(backend_dir / "alembic"))
    cfg.set_main_option("sqlalchemy.url", f"sqlite:///{db_path}")

    command.upgrade(cfg, "0010_apple_health_sync")
    engine = create_engine(f"sqlite:///{db_path}")
    inspector = inspect(engine)
    tables = set(inspector.get_table_names())
    assert "health_sleep_nights" in tables
    assert "health_workouts" in tables
    engine.dispose()

    command.downgrade(cfg, "0009_habit_tracker")
    engine2 = create_engine(f"sqlite:///{db_path}")
    tables_after = set(inspect(engine2).get_table_names())
    assert "health_sleep_nights" not in tables_after
    assert "health_workouts" not in tables_after
    engine2.dispose()


def test_sleep_upsert_idempotency_and_habit_streak(
    client: TestClient, db_session: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    today = date(2026, 12, 19)
    _patch_today(monkeypatch, today)

    habit = Habit(
        title="Sleep 7.5h+",
        cadence_type=HabitCadence.DAILY.value,
        metric_type=HabitMetricType.QUANTITY.value,
        direction=HabitDirection.AT_LEAST.value,
        target_value=7.5,
        unit="ore",
        start_date=today - timedelta(days=5),
        health_metric_key="sleep_hours",
    )
    db_session.add(habit)
    db_session.commit()

    # First sync: partial 6.5h (390 min)
    resp1 = client.post(
        "/api/v1/health/sync",
        json={
            "device_name": "iPhone di Giuseppe",
            "sleep_nights": [
                {
                    "sleep_date": today.isoformat(),
                    "total_sleep_minutes": 390.0,
                    "in_bed_minutes": 420.0,
                    "rem_minutes": 90.0,
                    "core_minutes": 210.0,
                    "deep_minutes": 90.0,
                    "source_name": "Apple Watch",
                }
            ],
        },
    )
    assert resp1.status_code == 200
    body1 = resp1.json()
    assert body1["sleep_upserted"] == 1
    assert body1["habit_logs_upserted"] == 1

    assert db_session.query(HealthSleepNight).count() == 1
    assert db_session.query(HabitLog).filter(HabitLog.habit_id == habit.id).count() == 1

    habits_list = client.get("/api/v1/habits").json()
    h_out = next(h for h in habits_list if h["id"] == str(habit.id))
    assert h_out["today_status"] == "partial"
    assert h_out["today_value"] == 6.5
    assert h_out["current_streak"] == 0

    # Second sync same sleep_date: updated to 7.8h (468 min) -> completed + streak 1
    resp2 = client.post(
        "/api/v1/health/sync",
        json={
            "device_name": "iPhone di Giuseppe",
            "sleep_nights": [
                {
                    "sleep_date": today.isoformat(),
                    "total_sleep_minutes": 468.0,
                    "in_bed_minutes": 490.0,
                    "source_name": "Apple Watch",
                }
            ],
        },
    )
    assert resp2.status_code == 200
    assert db_session.query(HealthSleepNight).count() == 1
    assert db_session.query(HabitLog).filter(HabitLog.habit_id == habit.id).count() == 1

    habits_list2 = client.get("/api/v1/habits").json()
    h_out2 = next(h for h in habits_list2 if h["id"] == str(habit.id))
    assert h_out2["today_status"] == "completed"
    assert h_out2["today_value"] == 7.8
    assert h_out2["current_streak"] == 1


def test_workout_without_linked_task_updates_count_and_minutes_idempotently(
    client: TestClient, db_session: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    today = date(2026, 12, 19)
    _patch_today(monkeypatch, today)

    h_count = Habit(
        title="Workout 3x/week",
        cadence_type=HabitCadence.WEEKLY.value,
        metric_type=HabitMetricType.COUNT.value,
        direction=HabitDirection.AT_LEAST.value,
        target_value=3.0,
        start_date=today - timedelta(days=7),
        health_metric_key="workout_count",
    )
    h_minutes = Habit(
        title="Active Minutes",
        cadence_type=HabitCadence.DAILY.value,
        metric_type=HabitMetricType.QUANTITY.value,
        direction=HabitDirection.AT_LEAST.value,
        target_value=30.0,
        unit="min",
        start_date=today - timedelta(days=7),
        health_metric_key="workout_minutes",
    )
    db_session.add_all([h_count, h_minutes])
    db_session.commit()

    workout_payload = {
        "external_id": "hk-wo-1001",
        "workout_date": today.isoformat(),
        "activity_type": "running",
        "activity_name": "Corsa",
        "started_at": datetime(2026, 12, 19, 8, 0, tzinfo=timezone.utc).isoformat(),
        "ended_at": datetime(2026, 12, 19, 8, 45, tzinfo=timezone.utc).isoformat(),
        "duration_minutes": 45.0,
        "active_energy_kcal": 420.0,
        "distance_meters": 7500.0,
        "avg_heart_rate": 152.0,
        "is_indoor": False,
        "source_name": "Apple Watch",
    }

    r1 = client.post("/api/v1/health/sync", json={"workouts": [workout_payload]})
    assert r1.status_code == 200
    d1 = r1.json()
    assert d1["workouts_upserted"] == 1
    assert d1["workouts_counted"] == 1
    assert d1["workouts_excluded"] == 0
    assert d1["habit_logs_upserted"] == 2
    assert d1["tasks_completed"] == 0

    count_logs = db_session.query(HabitLog).filter(HabitLog.habit_id == h_count.id).all()
    min_logs = db_session.query(HabitLog).filter(HabitLog.habit_id == h_minutes.id).all()
    assert len(count_logs) == 1
    assert count_logs[0].source == HabitLogSource.APPLE_HEALTH.value
    assert count_logs[0].value == 1.0
    assert len(min_logs) == 1
    assert min_logs[0].source == HabitLogSource.APPLE_HEALTH.value
    assert min_logs[0].value == 45.0

    # Repeat sync: completely idempotent
    r2 = client.post("/api/v1/health/sync", json={"workouts": [workout_payload]})
    assert r2.status_code == 200
    assert db_session.query(HealthWorkout).count() == 1
    assert db_session.query(HabitLog).filter(HabitLog.habit_id == h_count.id).count() == 1
    assert db_session.query(HabitLog).filter(HabitLog.habit_id == h_minutes.id).count() == 1


def test_workout_auto_completes_linked_recurring_task_with_zero_double_counting(
    client: TestClient, db_session: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    today = date(2026, 12, 19)
    _patch_today(monkeypatch, today)

    area = db_session.query(Area).first()
    assert area is not None
    project = Project(area_id=area.id, name="Fitness")
    db_session.add(project)
    db_session.flush()

    habit = Habit(
        title="Allenamento",
        cadence_type=HabitCadence.WEEKLY.value,
        metric_type=HabitMetricType.COUNT.value,
        direction=HabitDirection.AT_LEAST.value,
        target_value=3.0,
        start_date=today - timedelta(days=7),
        linked_project_id=project.id,
        health_metric_key="workout_count",
    )
    db_session.add(habit)
    db_session.flush()

    task = Task(
        title="Allenamento quotidiano",
        status=TaskStatus.ACTIVE.value,
        due_date=today,
        area_id=area.id,
        project_id=project.id,
        habit_id=habit.id,
        recurrence_rule={"frequency": "daily", "interval": 1},
    )
    db_session.add(task)
    db_session.commit()

    payload = {
        "workouts": [
            {
                "external_id": "hk-wo-task-1",
                "workout_date": today.isoformat(),
                "activity_type": "strength",
                "activity_name": "Allenamento funzionale",
                "started_at": datetime(2026, 12, 19, 17, 0, tzinfo=timezone.utc).isoformat(),
                "ended_at": datetime(2026, 12, 19, 17, 50, tzinfo=timezone.utc).isoformat(),
                "duration_minutes": 50.0,
            }
        ]
    }

    r1 = client.post("/api/v1/health/sync", json=payload)
    assert r1.status_code == 200
    d1 = r1.json()
    assert d1["tasks_completed"] == 1
    assert d1["completed_task_ids"] == [str(task.id)]
    assert d1["completed_task_titles"] == ["Allenamento quotidiano"]

    db_session.expire_all()
    refreshed_task = db_session.get(Task, task.id)
    assert refreshed_task is not None
    assert refreshed_task.status == TaskStatus.DONE.value

    # Next recurring occurrence spawned for tomorrow
    next_occ = (
        db_session.query(Task)
        .filter(Task.recurrence_parent_id == task.id)
        .one_or_none()
    )
    assert next_occ is not None
    assert next_occ.due_date == today + timedelta(days=1)
    assert next_occ.status == TaskStatus.ACTIVE.value

    # ZERO double counting: exactly 1 HabitLog (sourced from task)
    logs = db_session.query(HabitLog).filter(HabitLog.habit_id == habit.id).all()
    assert len(logs) == 1
    assert logs[0].source == HabitLogSource.TASK.value
    assert logs[0].task_id == task.id

    wo = db_session.query(HealthWorkout).filter(HealthWorkout.external_id == "hk-wo-task-1").one()
    assert wo.matched_task_id == task.id

    # Re-syncing the exact same workout is completely idempotent
    r2 = client.post("/api/v1/health/sync", json=payload)
    assert r2.status_code == 200
    d2 = r2.json()
    assert d2["tasks_completed"] == 0
    assert d2["habit_logs_upserted"] == 0
    assert db_session.query(HabitLog).filter(HabitLog.habit_id == habit.id).count() == 1
    assert db_session.query(Task).filter(Task.recurrence_parent_id == task.id).count() == 1


def test_workout_keyword_tie_breaker_picks_matching_task(
    client: TestClient, db_session: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    today = date(2026, 12, 19)
    _patch_today(monkeypatch, today)

    habit = Habit(
        title="Sport",
        cadence_type=HabitCadence.WEEKLY.value,
        metric_type=HabitMetricType.COUNT.value,
        direction=HabitDirection.AT_LEAST.value,
        target_value=3.0,
        start_date=today - timedelta(days=7),
        health_metric_key="workout_count",
    )
    db_session.add(habit)
    db_session.flush()

    t_gym = Task(
        title="Palestra",
        status=TaskStatus.ACTIVE.value,
        due_date=today,
        habit_id=habit.id,
    )
    t_run = Task(
        title="Corsa al parco",
        status=TaskStatus.ACTIVE.value,
        due_date=today,
        habit_id=habit.id,
    )
    db_session.add_all([t_gym, t_run])
    db_session.commit()

    resp = client.post(
        "/api/v1/health/sync",
        json={
            "workouts": [
                {
                    "external_id": "hk-wo-run-tie",
                    "workout_date": today.isoformat(),
                    "activity_type": "running",
                    "activity_name": "Corsa",
                    "started_at": datetime(2026, 12, 19, 9, 0, tzinfo=timezone.utc).isoformat(),
                    "ended_at": datetime(2026, 12, 19, 9, 35, tzinfo=timezone.utc).isoformat(),
                    "duration_minutes": 35.0,
                }
            ]
        },
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["tasks_completed"] == 1
    assert data["completed_task_ids"] == [str(t_run.id)]

    db_session.expire_all()
    assert db_session.get(Task, t_run.id).status == TaskStatus.DONE.value
    assert db_session.get(Task, t_gym.id).status == TaskStatus.ACTIVE.value


def test_workout_filtering_short_and_excluded_types(
    client: TestClient, db_session: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    today = date(2026, 12, 19)
    _patch_today(monkeypatch, today)

    habit = Habit(
        title="Workout",
        cadence_type=HabitCadence.DAILY.value,
        metric_type=HabitMetricType.COUNT.value,
        direction=HabitDirection.AT_LEAST.value,
        target_value=1.0,
        start_date=today,
        health_metric_key="workout_count",
    )
    db_session.add(habit)
    db_session.flush()

    task = Task(
        title="Allenamento",
        status=TaskStatus.ACTIVE.value,
        due_date=today,
        habit_id=habit.id,
    )
    db_session.add(task)
    db_session.commit()

    resp = client.post(
        "/api/v1/health/sync",
        json={
            "workouts": [
                {
                    "external_id": "hk-short",
                    "workout_date": today.isoformat(),
                    "activity_type": "running",
                    "activity_name": "Corsa breve",
                    "started_at": datetime(2026, 12, 19, 7, 0, tzinfo=timezone.utc).isoformat(),
                    "ended_at": datetime(2026, 12, 19, 7, 10, tzinfo=timezone.utc).isoformat(),
                    "duration_minutes": 10.0,
                },
                {
                    "external_id": "hk-walk",
                    "workout_date": today.isoformat(),
                    "activity_type": "walking",
                    "activity_name": "Camminata",
                    "started_at": datetime(2026, 12, 19, 12, 0, tzinfo=timezone.utc).isoformat(),
                    "ended_at": datetime(2026, 12, 19, 12, 40, tzinfo=timezone.utc).isoformat(),
                    "duration_minutes": 40.0,
                },
            ]
        },
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["workouts_upserted"] == 2
    assert data["workouts_counted"] == 0
    assert data["workouts_excluded"] == 2
    assert data["habit_logs_upserted"] == 0
    assert data["tasks_completed"] == 0

    workouts = db_session.query(HealthWorkout).all()
    assert len(workouts) == 2
    assert all(w.counts_for_habits is False for w in workouts)
    assert db_session.query(HabitLog).count() == 0
    assert db_session.get(Task, task.id).status == TaskStatus.ACTIVE.value


def test_sport_specific_habit_key_only_matches_that_sport(
    client: TestClient, db_session: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    today = date(2026, 12, 19)
    _patch_today(monkeypatch, today)

    h_run = Habit(
        title="Corsa",
        cadence_type=HabitCadence.WEEKLY.value,
        metric_type=HabitMetricType.COUNT.value,
        direction=HabitDirection.AT_LEAST.value,
        target_value=2.0,
        start_date=today,
        health_metric_key="workout:running",
    )
    db_session.add(h_run)
    db_session.commit()

    resp = client.post(
        "/api/v1/health/sync",
        json={
            "workouts": [
                {
                    "external_id": "hk-cycle-1",
                    "workout_date": today.isoformat(),
                    "activity_type": "cycling",
                    "activity_name": "Bici",
                    "started_at": datetime(2026, 12, 19, 10, 0, tzinfo=timezone.utc).isoformat(),
                    "ended_at": datetime(2026, 12, 19, 10, 45, tzinfo=timezone.utc).isoformat(),
                    "duration_minutes": 45.0,
                }
            ]
        },
    )
    assert resp.status_code == 200
    assert resp.json()["habit_logs_upserted"] == 0
    assert db_session.query(HabitLog).filter(HabitLog.habit_id == h_run.id).count() == 0

    resp2 = client.post(
        "/api/v1/health/sync",
        json={
            "workouts": [
                {
                    "external_id": "hk-run-1",
                    "workout_date": today.isoformat(),
                    "activity_type": "running",
                    "activity_name": "Corsa",
                    "started_at": datetime(2026, 12, 19, 11, 0, tzinfo=timezone.utc).isoformat(),
                    "ended_at": datetime(2026, 12, 19, 11, 30, tzinfo=timezone.utc).isoformat(),
                    "duration_minutes": 30.0,
                }
            ]
        },
    )
    assert resp2.status_code == 200
    assert resp2.json()["habit_logs_upserted"] == 1
    assert db_session.query(HabitLog).filter(HabitLog.habit_id == h_run.id).count() == 1


def test_health_settings_validation_and_disabled_sync(
    client: TestClient, db_session: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    today = date(2026, 12, 19)
    _patch_today(monkeypatch, today)

    # Defaults
    get_resp = client.get("/api/v1/health/settings")
    assert get_resp.status_code == 200
    s0 = get_resp.json()
    assert s0["enabled"] is True
    assert s0["min_workout_minutes"] == 15
    assert s0["excluded_workout_types"] == ["walking"]
    assert s0["auto_complete_linked_tasks"] is True
    assert s0["backfill_days"] == 14

    # Invalid bounds -> 422
    assert client.patch("/api/v1/health/settings", json={"min_workout_minutes": 0}).status_code == 422
    assert client.patch("/api/v1/health/settings", json={"backfill_days": 91}).status_code == 422

    # Valid update + normalization
    patch_resp = client.patch(
        "/api/v1/health/settings",
        json={
            "enabled": False,
            "min_workout_minutes": 25,
            "excluded_workout_types": [" Walking ", "YOGA", "walking", ""],
            "auto_complete_linked_tasks": False,
            "backfill_days": 30,
        },
    )
    assert patch_resp.status_code == 200
    s1 = patch_resp.json()
    assert s1["enabled"] is False
    assert s1["min_workout_minutes"] == 25
    assert s1["excluded_workout_types"] == ["walking", "yoga"]
    assert s1["auto_complete_linked_tasks"] is False
    assert s1["backfill_days"] == 30

    # Disabled sync does not mutate DB
    sync_resp = client.post(
        "/api/v1/health/sync",
        json={
            "device_name": "iPhone",
            "sleep_nights": [{"sleep_date": today.isoformat(), "total_sleep_minutes": 480.0}],
        },
    )
    assert sync_resp.status_code == 200
    assert sync_resp.json()["sleep_upserted"] == 0
    assert db_session.query(HealthSleepNight).count() == 0


def test_health_summary_and_list_endpoints(
    client: TestClient, db_session: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    today = date(2026, 12, 19)
    _patch_today(monkeypatch, today)

    sleep_habit = Habit(
        title="Sleep",
        cadence_type=HabitCadence.DAILY.value,
        metric_type=HabitMetricType.QUANTITY.value,
        direction=HabitDirection.AT_LEAST.value,
        target_value=7.5,
        unit="ore",
        start_date=today - timedelta(days=10),
        health_metric_key="sleep_hours",
    )
    wo_habit = Habit(
        title="Workout",
        cadence_type=HabitCadence.WEEKLY.value,
        metric_type=HabitMetricType.COUNT.value,
        direction=HabitDirection.AT_LEAST.value,
        target_value=3.0,
        start_date=today - timedelta(days=10),
        health_metric_key="workout_count",
    )
    db_session.add_all([sleep_habit, wo_habit])
    db_session.flush()

    task = Task(
        title="Allenamento serale",
        status=TaskStatus.ACTIVE.value,
        due_date=today,
        habit_id=wo_habit.id,
    )
    db_session.add(task)
    db_session.commit()

    client.post(
        "/api/v1/health/sync",
        json={
            "device_name": "iPhone 16 Pro",
            "sleep_nights": [
                {"sleep_date": (today - timedelta(days=1)).isoformat(), "total_sleep_minutes": 420.0},
                {"sleep_date": today.isoformat(), "total_sleep_minutes": 480.0},
            ],
            "workouts": [
                {
                    "external_id": "hk-sum-1",
                    "workout_date": today.isoformat(),
                    "activity_type": "strength",
                    "activity_name": "Pesi",
                    "started_at": datetime(2026, 12, 19, 18, 0, tzinfo=timezone.utc).isoformat(),
                    "ended_at": datetime(2026, 12, 19, 18, 45, tzinfo=timezone.utc).isoformat(),
                    "duration_minutes": 45.0,
                },
                {
                    "external_id": "hk-sum-walk",
                    "workout_date": today.isoformat(),
                    "activity_type": "walking",
                    "activity_name": "Passeggiata",
                    "started_at": datetime(2026, 12, 19, 13, 0, tzinfo=timezone.utc).isoformat(),
                    "ended_at": datetime(2026, 12, 19, 13, 30, tzinfo=timezone.utc).isoformat(),
                    "duration_minutes": 30.0,
                },
            ],
        },
    )

    summary_resp = client.get("/api/v1/health/summary?days=14")
    assert summary_resp.status_code == 200
    s = summary_resp.json()
    assert s["enabled"] is True
    assert s["last_device_name"] == "iPhone 16 Pro"
    assert s["sleep_target_hours"] == 7.5
    assert s["sleep_habit_id"] == str(sleep_habit.id)
    assert s["sleep_nights_total"] == 2
    assert s["sleep_nights_passed"] == 1
    assert s["sleep_avg_hours"] == 7.5
    assert s["latest_sleep"]["sleep_date"] == today.isoformat()
    assert s["latest_sleep"]["meets_target"] is True
    assert s["workouts_total_count"] == 2
    assert s["workouts_counted_count"] == 1
    assert s["workouts_total_minutes"] == 45.0
    assert s["recent_workouts"][0]["matched_task_title"] == "Allenamento serale"

    sleep_list = client.get("/api/v1/health/sleep").json()
    assert len(sleep_list) == 2

    wo_counted = client.get("/api/v1/health/workouts?counted_only=true").json()
    assert len(wo_counted) == 1
    assert wo_counted[0]["external_id"] == "hk-sum-1"


def test_resync_after_exclusion_deletes_old_apple_health_habit_log(
    client: TestClient, db_session: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    today = date(2026, 12, 19)
    _patch_today(monkeypatch, today)

    habit = Habit(
        title="Workout",
        cadence_type=HabitCadence.WEEKLY.value,
        metric_type=HabitMetricType.COUNT.value,
        direction=HabitDirection.AT_LEAST.value,
        target_value=3.0,
        start_date=today - timedelta(days=7),
        health_metric_key="workout_count",
    )
    db_session.add(habit)
    db_session.commit()

    payload = {
        "workouts": [
            {
                "external_id": "hk-resync-excl",
                "workout_date": today.isoformat(),
                "activity_type": "running",
                "activity_name": "Corsa",
                "started_at": datetime(2026, 12, 19, 8, 0, tzinfo=timezone.utc).isoformat(),
                "ended_at": datetime(2026, 12, 19, 8, 20, tzinfo=timezone.utc).isoformat(),
                "duration_minutes": 20.0,
            }
        ]
    }

    r1 = client.post("/api/v1/health/sync", json=payload)
    assert r1.status_code == 200
    assert r1.json()["workouts_counted"] == 1
    assert db_session.query(HabitLog).filter(HabitLog.habit_id == habit.id).count() == 1

    # Increase min_workout_minutes above 20 and re-sync same workout
    assert client.patch("/api/v1/health/settings", json={"min_workout_minutes": 30}).status_code == 200
    r2 = client.post("/api/v1/health/sync", json=payload)
    assert r2.status_code == 200
    assert r2.json()["workouts_counted"] == 0
    assert r2.json()["workouts_excluded"] == 1

    wo = db_session.query(HealthWorkout).filter(HealthWorkout.external_id == "hk-resync-excl").one()
    assert wo.counts_for_habits is False
    assert db_session.query(HabitLog).filter(HabitLog.habit_id == habit.id).count() == 0


def test_resync_after_enabling_auto_complete_replaces_apple_health_log_with_task_log(
    client: TestClient, db_session: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    today = date(2026, 12, 19)
    _patch_today(monkeypatch, today)

    habit = Habit(
        title="Workout",
        cadence_type=HabitCadence.WEEKLY.value,
        metric_type=HabitMetricType.COUNT.value,
        direction=HabitDirection.AT_LEAST.value,
        target_value=3.0,
        start_date=today - timedelta(days=7),
        health_metric_key="workout_count",
    )
    db_session.add(habit)
    db_session.flush()

    task = Task(
        title="Allenamento",
        status=TaskStatus.ACTIVE.value,
        due_date=today,
        habit_id=habit.id,
    )
    db_session.add(task)
    db_session.commit()

    payload = {
        "workouts": [
            {
                "external_id": "hk-resync-task",
                "workout_date": today.isoformat(),
                "activity_type": "strength",
                "activity_name": "Palestra",
                "started_at": datetime(2026, 12, 19, 17, 0, tzinfo=timezone.utc).isoformat(),
                "ended_at": datetime(2026, 12, 19, 17, 45, tzinfo=timezone.utc).isoformat(),
                "duration_minutes": 45.0,
            }
        ]
    }

    # Sync with auto_complete_linked_tasks=False -> APPLE_HEALTH log created, task still active
    assert (
        client.patch("/api/v1/health/settings", json={"auto_complete_linked_tasks": False}).status_code
        == 200
    )
    r1 = client.post("/api/v1/health/sync", json=payload)
    assert r1.status_code == 200
    assert r1.json()["tasks_completed"] == 0
    logs1 = db_session.query(HabitLog).filter(HabitLog.habit_id == habit.id).all()
    assert len(logs1) == 1
    assert logs1[0].source == HabitLogSource.APPLE_HEALTH.value

    # Enable auto_complete_linked_tasks=True and re-sync -> task completed, old APPLE_HEALTH log deleted, only 1 TASK log remains
    assert (
        client.patch("/api/v1/health/settings", json={"auto_complete_linked_tasks": True}).status_code
        == 200
    )
    r2 = client.post("/api/v1/health/sync", json=payload)
    assert r2.status_code == 200
    assert r2.json()["tasks_completed"] == 1
    assert r2.json()["completed_task_ids"] == [str(task.id)]

    db_session.expire_all()
    assert db_session.get(Task, task.id).status == TaskStatus.DONE.value
    logs2 = db_session.query(HabitLog).filter(HabitLog.habit_id == habit.id).all()
    assert len(logs2) == 1
    assert logs2[0].source == HabitLogSource.TASK.value
    assert logs2[0].task_id == task.id
