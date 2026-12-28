from datetime import UTC, date, datetime, time, timedelta
from zoneinfo import ZoneInfo

from alembic.config import Config
from sqlalchemy import create_engine, inspect

from alembic import command
from app.core.config import settings
from app.models.task import Task, TaskStatus


def _today() -> date:
    return datetime.now(ZoneInfo(settings.app_timezone)).date()


def test_annual_plan_idempotent_create_and_partial_update(client):
    res1 = client.get("/api/v1/annual-plans/2026")
    assert res1.status_code == 200
    plan = res1.json()
    assert plan["year"] == 2026
    assert len(plan["quarters"]) == 4
    assert [q["quarter_number"] for q in plan["quarters"]] == [1, 2, 3, 4]
    assert set(plan["retrospective"].keys()) == {
        "work",
        "relationships_personal",
        "health",
        "finances",
        "other",
    }

    # Idempotent second GET returns same ID
    res2 = client.get("/api/v1/annual-plans/2026")
    assert res2.status_code == 200
    assert res2.json()["id"] == plan["id"]

    # Partial update merges retrospective keys
    upd1 = client.put(
        "/api/v1/annual-plans/2026",
        json={
            "year_title": "Anno della Costanza",
            "vision_3_5y": "Libertà di tempo e progetti ad impatto",
            "retrospective": {"work": "Ottimo anno tecnico"},
        },
    )
    assert upd1.status_code == 200
    p1 = upd1.json()
    assert p1["year_title"] == "Anno della Costanza"
    assert p1["retrospective"]["work"] == "Ottimo anno tecnico"
    assert p1["retrospective"]["health"] == ""

    upd2 = client.put(
        "/api/v1/annual-plans/2026",
        json={"retrospective": {"health": "Corsa 3x/settimana"}},
    )
    assert upd2.status_code == 200
    p2 = upd2.json()
    assert p2["retrospective"]["work"] == "Ottimo anno tecnico"
    assert p2["retrospective"]["health"] == "Corsa 3x/settimana"


def test_quarter_update_and_validation(client):
    res = client.put(
        "/api/v1/annual-plans/2026/quarters/1",
        json={"theme": "Fondamenta & Salute", "notes": "Focus su abitudini mattutine"},
    )
    assert res.status_code == 200
    q = res.json()
    assert q["quarter_number"] == 1
    assert q["theme"] == "Fondamenta & Salute"
    assert q["notes"] == "Focus su abitudini mattutine"

    bad = client.put("/api/v1/annual-plans/2026/quarters/5", json={"theme": "Invalid"})
    assert bad.status_code == 422


def test_goals_crud_filtering_linking_no_double_count_and_delete_unlink(client):
    plan = client.get("/api/v1/annual-plans/2026").json()
    q1_id = plan["quarters"][0]["id"]
    areas = client.get("/api/v1/areas").json()
    lavoro_id = areas[1]["id"]
    studio_id = areas[2]["id"]

    g_milestone = client.post(
        "/api/v1/goals",
        json={
            "title": "Lanciare Personal GTD v1",
            "year": 2026,
            "quarter_id": q1_id,
            "area_id": lavoro_id,
            "goal_type": "milestone",
            "target_value": 4,
            "current_value": 1,
            "unit": "milestone",
            "smart_actions": [
                {"id": "a1", "text": "Completare M1.1", "completed": True},
                {"id": "a2", "text": "Completare M1.2", "completed": False},
            ],
        },
    ).json()
    assert g_milestone["quarter_number"] == 1
    assert g_milestone["area_name"] == "Lavoro"
    assert len(g_milestone["smart_actions"]) == 2

    g_habit = client.post(
        "/api/v1/goals",
        json={
            "title": "Leggere 20 pagine al giorno",
            "year": 2026,
            "area_id": studio_id,
            "goal_type": "habit",
            "status": "active",
        },
    ).json()
    assert g_habit["goal_type"] == "habit"

    # Filter goals
    assert len(client.get("/api/v1/goals?year=2026").json()) == 2
    assert len(client.get("/api/v1/goals?goal_type=habit").json()) == 1
    assert len(client.get(f"/api/v1/goals?quarter_id={q1_id}").json()) == 1

    # Link project & tasks to g_milestone (including overlapping project+task goal_id)
    proj = client.post(
        "/api/v1/projects",
        json={"name": "GTD App", "area_id": lavoro_id, "goal_id": g_milestone["id"]},
    ).json()
    assert proj["goal_title"] == "Lanciare Personal GTD v1"

    # Task 1: linked via project only
    t1 = client.post(
        "/api/v1/tasks",
        json={"title": "Task via project", "project_id": proj["id"]},
    ).json()
    assert t1["goal_id"] is None

    # Task 2: linked BOTH directly and via project (must count ONCE)
    t2 = client.post(
        "/api/v1/tasks",
        json={
            "title": "Task both direct and project",
            "project_id": proj["id"],
            "goal_id": g_milestone["id"],
        },
    ).json()
    assert t2["goal_title"] == "Lanciare Personal GTD v1"

    # Complete Task 2
    client.post(f"/api/v1/tasks/{t2['id']}/complete")

    goals_list = client.get("/api/v1/goals?year=2026").json()
    gm = next(g for g in goals_list if g["id"] == g_milestone["id"])
    assert gm["linked_projects_count"] == 1
    assert gm["linked_tasks_count"] == 2  # not 3!
    assert gm["completed_tasks_count"] == 1

    # Patch goal progress
    patched = client.patch(
        f"/api/v1/goals/{g_milestone['id']}",
        json={"current_value": 2, "status": "completed"},
    ).json()
    assert patched["current_value"] == 2
    assert patched["status"] == "completed"

    # Delete goal -> unlinks project & task without deleting them
    del_res = client.delete(f"/api/v1/goals/{g_milestone['id']}")
    assert del_res.status_code == 204

    projs_after = client.get(f"/api/v1/projects?area_id={lavoro_id}").json()
    assert projs_after[0]["goal_id"] is None
    assert projs_after[0]["goal_title"] is None

    tasks_after = client.get(f"/api/v1/tasks?project_id={proj['id']}&view=all").json()
    assert len(tasks_after) == 2
    assert all(t["goal_id"] is None for t in tasks_after)


def test_weekly_review_flow_snapshot_and_history(client):
    today = _today()
    yesterday = (today - timedelta(days=1)).isoformat()
    in_3_days = (today + timedelta(days=3)).isoformat()

    areas = client.get("/api/v1/areas").json()
    home_id = areas[0]["id"]
    lavoro_id = areas[1]["id"]

    # Create previous week review with weekly_goals
    prev_ref = (today - timedelta(days=7)).isoformat()
    prev_review = client.post(
        "/api/v1/weekly-reviews/current", json={"reference_date": prev_ref}
    ).json()
    client.patch(
        f"/api/v1/weekly-reviews/{prev_review['id']}",
        json={
            "weekly_goals": [{"id": "wg1", "text": "Chiudere M1.1", "completed": True}],
        },
    )
    client.post(f"/api/v1/weekly-reviews/{prev_review['id']}/complete")

    # Create tasks across all snapshot buckets
    client.post("/api/v1/tasks", json={"title": "Inbox item"})
    client.post("/api/v1/tasks", json={"title": "Overdue item", "due_date": yesterday})
    client.post("/api/v1/tasks", json={"title": "Today item", "due_date": today.isoformat()})
    client.post("/api/v1/tasks", json={"title": "Week item", "due_date": in_3_days})
    client.post("/api/v1/tasks", json={"title": "Unscheduled Home", "area_id": home_id})
    client.post("/api/v1/tasks", json={"title": "Unscheduled Lavoro", "area_id": lavoro_id})
    client.post("/api/v1/tasks", json={"title": "Waiting", "status": "waiting_for"})
    client.post("/api/v1/tasks", json={"title": "Someday", "status": "someday_maybe"})

    done_task = client.post("/api/v1/tasks", json={"title": "Done this week"}).json()
    client.post(f"/api/v1/tasks/{done_task['id']}/complete")

    # Create a goal for current year
    client.post("/api/v1/goals", json={"title": "Goal corrente", "year": today.year})

    # Start/resume current week review
    cur = client.post("/api/v1/weekly-reviews/current").json()
    assert cur["status"] == "in_progress"
    assert len(cur["checklist_state"]) == 11
    assert all(v is False for v in cur["checklist_state"].values())

    # Partial checklist merge
    upd1 = client.patch(
        f"/api/v1/weekly-reviews/{cur['id']}",
        json={"checklist_state": {"email_reviewed": True}},
    ).json()
    assert upd1["checklist_state"]["email_reviewed"] is True
    assert upd1["checklist_state"]["brain_dump_done"] is False

    upd2 = client.patch(
        f"/api/v1/weekly-reviews/{cur['id']}",
        json={
            "checklist_state": {"brain_dump_done": True},
            "went_well": "Focus alto",
            "stop_doing": "Multitasking",
            "start_doing": "Timeboxing",
            "weekly_goals": [{"id": "wg2", "text": "Completare M1.2", "completed": False}],
        },
    ).json()
    assert upd2["checklist_state"]["email_reviewed"] is True
    assert upd2["checklist_state"]["brain_dump_done"] is True

    # Snapshot verification
    snap = client.get(f"/api/v1/weekly-reviews/{cur['id']}/snapshot").json()
    assert len(snap["inbox_tasks"]) == 1
    assert len(snap["overdue_tasks"]) == 1
    assert len(snap["today_tasks"]) == 1
    assert len(snap["week_tasks"]) == 2  # today + in_3_days
    assert len(snap["unscheduled_home_tasks"]) == 1
    assert len(snap["unscheduled_project_tasks"]) == 1
    assert len(snap["waiting_for_tasks"]) == 1
    assert len(snap["someday_maybe_tasks"]) == 1
    assert len(snap["annual_goals"]) == 1
    assert snap["completed_this_week_count"] >= 1
    assert len(snap["previous_week_goals"]) == 1
    assert snap["previous_week_goals"][0]["text"] == "Chiudere M1.1"
    assert snap["previous_week_review_id"] == prev_review["id"]
    assert snap["previous_week_start_date"] == prev_review["week_start_date"]
    assert snap["is_past_week"] is False

    # Complete current review
    comp = client.post(f"/api/v1/weekly-reviews/{cur['id']}/complete").json()
    assert comp["status"] == "completed"
    assert comp["completed_at"] is not None

    # History ordered desc
    history = client.get("/api/v1/weekly-reviews").json()
    assert len(history) == 2
    assert history[0]["id"] == cur["id"]
    assert history[1]["id"] == prev_review["id"]


def test_weekly_review_future_week_rejected(client):
    today = _today()
    future_ref = (today + timedelta(days=7)).isoformat()
    res = client.post("/api/v1/weekly-reviews/current", json={"reference_date": future_ref})
    assert res.status_code == 422
    assert res.json()["detail"] == "Cannot create a weekly review for a future week"


def test_weekly_review_past_week_snapshot_bounds_and_metadata(client, db_session):
    today = _today()
    tz = ZoneInfo(settings.app_timezone)
    last_week_ref = today - timedelta(days=7)
    last_monday = last_week_ref - timedelta(days=last_week_ref.weekday())

    # Create past week review (no earlier review exists)
    past_review = client.post(
        "/api/v1/weekly-reviews/current",
        json={"reference_date": last_week_ref.isoformat()},
    ).json()

    # Task completed inside last week
    past_done_dt = datetime.combine(last_monday + timedelta(days=2), time(12, 0), tzinfo=tz)
    t_past = Task(
        title="Done last week",
        status=TaskStatus.DONE.value,
        completed_at=past_done_dt.astimezone(UTC),
    )
    # Task completed this week (must NOT be counted in last week's snapshot)
    t_now = Task(
        title="Done this week",
        status=TaskStatus.DONE.value,
        completed_at=datetime.combine(today, time(12, 0), tzinfo=tz).astimezone(UTC),
    )
    db_session.add_all([t_past, t_now])
    db_session.commit()

    snap = client.get(f"/api/v1/weekly-reviews/{past_review['id']}/snapshot").json()
    assert snap["completed_this_week_count"] == 1
    assert snap["previous_week_review_id"] is None
    assert snap["previous_week_start_date"] is None
    assert snap["is_past_week"] is True


def test_patch_weekly_review_goal_checkoff_notes_and_404s(client):
    review = client.post("/api/v1/weekly-reviews/current").json()
    client.patch(
        f"/api/v1/weekly-reviews/{review['id']}",
        json={
            "went_well": "Good focus",
            "weekly_goals": [
                {"id": "g1", "text": "First goal", "completed": False, "notes": "  initial  "},
                {"id": "g2", "text": "Second goal", "completed": False},
            ],
        },
    )

    # Check off g1 and update notes (trimmed)
    res1 = client.patch(
        f"/api/v1/weekly-reviews/{review['id']}/goals/g1",
        json={"completed": True, "notes": "  Updated note  "},
    )
    assert res1.status_code == 200
    body1 = res1.json()
    assert body1["went_well"] == "Good focus"
    g1 = next(g for g in body1["weekly_goals"] if g["id"] == "g1")
    g2 = next(g for g in body1["weekly_goals"] if g["id"] == "g2")
    assert g1["completed"] is True
    assert g1["notes"] == "Updated note"
    assert g2["completed"] is False
    assert g2["notes"] is None

    # Clear notes with whitespace-only string -> becomes None, completed remains True
    res2 = client.patch(
        f"/api/v1/weekly-reviews/{review['id']}/goals/g1",
        json={"notes": "   "},
    )
    assert res2.status_code == 200
    g1_after = next(g for g in res2.json()["weekly_goals"] if g["id"] == "g1")
    assert g1_after["completed"] is True
    assert g1_after["notes"] is None

    # Clear notes with explicit None
    res3 = client.patch(
        f"/api/v1/weekly-reviews/{review['id']}/goals/g1",
        json={"notes": "Keep me"},
    )
    assert res3.status_code == 200
    res4 = client.patch(
        f"/api/v1/weekly-reviews/{review['id']}/goals/g1",
        json={"notes": None},
    )
    assert res4.status_code == 200
    g1_cleared = next(g for g in res4.json()["weekly_goals"] if g["id"] == "g1")
    assert g1_cleared["notes"] is None

    # 404 for unknown goal_id
    res_missing_goal = client.patch(
        f"/api/v1/weekly-reviews/{review['id']}/goals/nonexistent",
        json={"completed": True},
    )
    assert res_missing_goal.status_code == 404

    # 404 for unknown review_id
    res_missing_review = client.patch(
        "/api/v1/weekly-reviews/00000000-0000-0000-0000-000000000000/goals/g1",
        json={"completed": True},
    )
    assert res_missing_review.status_code == 404


def test_complete_weekly_review_preserves_completed_at(client, db_session):
    review = client.post("/api/v1/weekly-reviews/current").json()
    first = client.post(f"/api/v1/weekly-reviews/{review['id']}/complete").json()
    assert first["completed_at"] is not None

    second = client.post(f"/api/v1/weekly-reviews/{review['id']}/complete").json()
    assert second["status"] == "completed"
    assert second["completed_at"] == first["completed_at"]


def test_alembic_upgrade_head_includes_m1_2_tables(tmp_path):
    db_file = tmp_path / "alembic_m1_2.db"
    db_url = f"sqlite:///{db_file}"

    cfg = Config("alembic.ini")
    cfg.set_main_option("sqlalchemy.url", db_url)
    command.upgrade(cfg, "head")

    engine = create_engine(db_url)
    tables = set(inspect(engine).get_table_names())
    assert {
        "areas",
        "projects",
        "tasks",
        "annual_plans",
        "quarters",
        "goals",
        "weekly_reviews",
    }.issubset(tables)
    engine.dispose()
