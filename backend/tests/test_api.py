from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

from alembic.config import Config
from sqlalchemy import create_engine, inspect

from alembic import command
from app.core.config import settings


def _today() -> date:
    return datetime.now(ZoneInfo(settings.app_timezone)).date()


def test_health_and_cors(client):
    res = client.get("/health", headers={"Origin": "http://localhost:3000"})
    assert res.status_code == 200
    assert res.json() == {"status": "ok"}
    assert res.headers.get("access-control-allow-origin") == "http://localhost:3000"


def test_default_areas_seeded(client):
    res = client.get("/api/v1/areas")
    assert res.status_code == 200
    areas = res.json()
    assert [a["slug"] for a in areas] == ["home", "lavoro", "studio"]
    assert all(a["task_count"] == 0 for a in areas)
    assert all(a["projects"] == [] for a in areas)


def test_projects_crud_and_nested_tree(client):
    areas = client.get("/api/v1/areas").json()
    home_id = areas[0]["id"]

    # Create parent project
    res = client.post(
        "/api/v1/projects",
        json={"name": "Regali", "area_id": home_id, "color": "#f59e0b"},
    )
    assert res.status_code == 201
    parent = res.json()
    assert parent["name"] == "Regali"
    assert parent["area_id"] == home_id

    # Create subproject inheriting area_id from parent
    res_sub = client.post(
        "/api/v1/projects",
        json={"name": "Natale", "parent_id": parent["id"]},
    )
    assert res_sub.status_code == 201
    sub = res_sub.json()
    assert sub["area_id"] == home_id
    assert sub["parent_id"] == parent["id"]

    # Verify nested tree in /areas
    areas_after = client.get("/api/v1/areas").json()
    home_projects = areas_after[0]["projects"]
    assert len(home_projects) == 1
    assert home_projects[0]["name"] == "Regali"
    assert len(home_projects[0]["subprojects"]) == 1
    assert home_projects[0]["subprojects"][0]["name"] == "Natale"

    # List projects filtered by area_id
    listed = client.get(f"/api/v1/projects?area_id={home_id}").json()
    assert len(listed) == 2

    # Update project
    upd = client.patch(f"/api/v1/projects/{sub['id']}", json={"name": "Natale 2026"})
    assert upd.status_code == 200
    assert upd.json()["name"] == "Natale 2026"

    # Self-parent rejected
    bad = client.patch(f"/api/v1/projects/{parent['id']}", json={"parent_id": parent["id"]})
    assert bad.status_code == 422

    # Delete parent
    deleted = client.delete(f"/api/v1/projects/{parent['id']}")
    assert deleted.status_code == 204
    assert client.get(f"/api/v1/projects?area_id={home_id}").json() == []


def test_task_creation_auto_status_and_validation(client):
    areas = client.get("/api/v1/areas").json()
    lavoro_id = areas[1]["id"]
    proj = client.post("/api/v1/projects", json={"name": "API", "area_id": lavoro_id}).json()

    # Plain task -> inbox
    t1 = client.post("/api/v1/tasks", json={"title": "Idea veloce"}).json()
    assert t1["status"] == "inbox"
    assert t1["priority"] == 4

    # Task with project -> auto-fills area_id and sets active
    t2 = client.post(
        "/api/v1/tasks", json={"title": "Scrivere endpoint", "project_id": proj["id"]}
    ).json()
    assert t2["status"] == "active"
    assert t2["area_id"] == lavoro_id
    assert t2["area_name"] == "Lavoro"
    assert t2["project_name"] == "API"

    # Blank title rejected
    bad = client.post("/api/v1/tasks", json={"title": "   "})
    assert bad.status_code == 422


def test_parse_preview_and_quick_add(client):
    areas = client.get("/api/v1/areas").json()
    home_id = areas[0]["id"]
    client.post("/api/v1/projects", json={"name": "Regali", "area_id": home_id})

    # Preview does not persist
    preview = client.post(
        "/api/v1/tasks/parse-preview",
        json={"text": "Comprare regalo #Home/Regali !!1 domani ~30m"},
    )
    assert preview.status_code == 200
    pdata = preview.json()
    assert pdata["title"] == "Comprare regalo"
    assert pdata["priority"] == 1
    assert pdata["estimated_minutes"] == 30
    assert pdata["area_name"] == "Home"
    assert pdata["project_name"] == "Regali"
    assert pdata["status"] == "active"
    assert client.get("/api/v1/tasks?view=all").json() == []

    # Quick-add persists
    qa = client.post(
        "/api/v1/tasks/quick-add",
        json={"text": "Comprare regalo #Home/Regali !!1 domani ~30m"},
    )
    assert qa.status_code == 201
    qdata = qa.json()
    assert qdata["task"]["title"] == "Comprare regalo"
    assert qdata["warnings"] == []

    # Unknown #tag stays in inbox with warning
    qa_unknown = client.post(
        "/api/v1/tasks/quick-add",
        json={"text": "Test #inesistente"},
    )
    assert qa_unknown.status_code == 201
    qu = qa_unknown.json()
    assert qu["task"]["status"] == "inbox"
    assert qu["task"]["area_id"] is None
    assert len(qu["warnings"]) == 1

    # Empty title after parsing -> 422
    bad = client.post("/api/v1/tasks/quick-add", json={"text": "#Home !!1"})
    assert bad.status_code == 422


def test_views_counts_patch_postpone_and_complete(client):
    today = _today()
    yesterday = (today - timedelta(days=1)).isoformat()
    tomorrow = (today + timedelta(days=1)).isoformat()
    next_week = (today + timedelta(days=5)).isoformat()

    areas = client.get("/api/v1/areas").json()
    home_id = areas[0]["id"]
    lavoro_id = areas[1]["id"]

    # Create tasks across views
    client.post("/api/v1/tasks", json={"title": "In inbox"})
    t_overdue = client.post(
        "/api/v1/tasks",
        json={"title": "Scaduto", "due_date": yesterday, "priority": 1},
    ).json()
    client.post("/api/v1/tasks", json={"title": "Oggi", "due_date": today.isoformat()})
    client.post("/api/v1/tasks", json={"title": "Prossimo", "due_date": next_week})
    client.post(
        "/api/v1/tasks",
        json={"title": "In attesa", "status": "waiting_for", "area_id": lavoro_id},
    )
    client.post(
        "/api/v1/tasks",
        json={"title": "Forse", "status": "someday_maybe", "area_id": home_id},
    )
    client.post(
        "/api/v1/tasks",
        json={"title": "Senza data", "area_id": home_id},
    )

    counts = client.get("/api/v1/tasks/counts").json()
    assert counts["inbox"] == 1
    assert counts["overdue"] == 1
    assert counts["today"] == 2  # overdue + today
    assert counts["upcoming"] == 2  # today + next_week
    assert counts["waiting_for"] == 1
    assert counts["someday_maybe"] == 1

    # View filters
    assert len(client.get("/api/v1/tasks?view=inbox").json()) == 1
    assert len(client.get("/api/v1/tasks?view=today").json()) == 2
    assert len(client.get("/api/v1/tasks?view=overdue").json()) == 1
    assert len(client.get("/api/v1/tasks?view=upcoming").json()) == 2
    assert len(client.get("/api/v1/tasks?view=waiting_for").json()) == 1
    assert len(client.get("/api/v1/tasks?view=someday_maybe").json()) == 1
    assert len(client.get("/api/v1/tasks?view=unscheduled").json()) == 4
    assert len(client.get("/api/v1/tasks?q=Scaduto").json()) == 1

    # Patch due_date later -> increments postpone_count
    patched = client.patch(
        f"/api/v1/tasks/{t_overdue['id']}",
        json={"due_date": tomorrow},
    ).json()
    assert patched["postpone_count"] == 1

    # Patch due_date earlier -> does NOT increment postpone_count
    patched_earlier = client.patch(
        f"/api/v1/tasks/{t_overdue['id']}",
        json={"due_date": today.isoformat()},
    ).json()
    assert patched_earlier["postpone_count"] == 1

    # Complete toggle -> done, then back to active
    comp1 = client.post(f"/api/v1/tasks/{t_overdue['id']}/complete").json()
    assert comp1["status"] == "done"
    assert comp1["completed_at"] is not None
    assert len(client.get("/api/v1/tasks?view=completed").json()) == 1

    comp2 = client.post(f"/api/v1/tasks/{t_overdue['id']}/complete").json()
    assert comp2["status"] == "active"
    assert comp2["completed_at"] is None

    # Delete task
    del_res = client.delete(f"/api/v1/tasks/{t_overdue['id']}")
    assert del_res.status_code == 204
    assert client.patch(f"/api/v1/tasks/{t_overdue['id']}", json={"title": "X"}).status_code == 404


def test_alembic_initial_migration(tmp_path):
    db_file = tmp_path / "alembic_test.db"
    db_url = f"sqlite:///{db_file}"

    cfg = Config("alembic.ini")
    cfg.set_main_option("sqlalchemy.url", db_url)
    command.upgrade(cfg, "head")

    engine = create_engine(db_url)
    inspector = inspect(engine)
    tables = set(inspector.get_table_names())
    assert {"areas", "projects", "tasks"}.issubset(tables)
    task_cols = {c["name"] for c in inspector.get_columns("tasks")}
    assert {"recurrence_rule", "recurrence_parent_id", "recurrence_occurrence_index"}.issubset(
        task_cols
    )
    task_indexes = {idx["name"] for idx in inspector.get_indexes("tasks")}
    assert "ix_tasks_recurrence_parent_id" in task_indexes

    with engine.connect() as conn:
        rows = conn.exec_driver_sql("SELECT slug FROM areas ORDER BY sort_order").fetchall()
        assert [r[0] for r in rows] == ["home", "lavoro", "studio"]

    task_cols = {c["name"] for c in inspector.get_columns("tasks")}
    assert {
        "recurrence_rule",
        "recurrence_parent_id",
        "recurrence_occurrence_index",
    }.issubset(task_cols)
    task_indexes = {idx["name"] for idx in inspector.get_indexes("tasks")}
    assert "ix_tasks_recurrence_parent_id" in task_indexes
    engine.dispose()


def test_recurring_task_crud_and_completion_lifecycle(client):
    today = _today()
    yesterday = today - timedelta(days=1)

    # 1. Create recurring task without due_date -> auto-computes first occurrence & normalizes
    res = client.post(
        "/api/v1/tasks",
        json={
            "title": "Leggere 20 pagine",
            "recurrence_rule": {"frequency": "daily", "interval": 2},
        },
    )
    assert res.status_code == 201
    t1 = res.json()
    assert t1["status"] == "active"
    assert t1["due_date"] == today.isoformat()
    assert t1["recurrence_rule"]["label"] == "Ogni 2 giorni"
    assert t1["recurrence_occurrence_index"] == 1
    assert t1["recurrence_parent_id"] is None

    # 2. Patch recurrence_rule -> normalizes, and setting None clears it
    patch_res = client.patch(
        f"/api/v1/tasks/{t1['id']}",
        json={"recurrence_rule": {"frequency": "weekly"}},
    )
    assert patch_res.status_code == 200
    assert patch_res.json()["recurrence_rule"]["weekdays"] == [today.weekday()]

    clear_res = client.patch(
        f"/api/v1/tasks/{t1['id']}",
        json={"recurrence_rule": None},
    )
    assert clear_res.status_code == 200
    assert clear_res.json()["recurrence_rule"] is None

    # 3. Overdue recurring task completed -> next occurrence computed from today, not due_date
    overdue_res = client.post(
        "/api/v1/tasks",
        json={
            "title": "Controllare posta",
            "due_date": yesterday.isoformat(),
            "recurrence_rule": {"frequency": "daily", "interval": 3, "max_occurrences": 2},
        },
    )
    assert overdue_res.status_code == 201
    parent = overdue_res.json()

    comp = client.post(f"/api/v1/tasks/{parent['id']}/complete")
    assert comp.status_code == 200
    comp_data = comp.json()
    assert comp_data["status"] == "done"

    active_tasks = client.get("/api/v1/tasks?view=all").json()
    children = [t for t in active_tasks if t["recurrence_parent_id"] == parent["id"]]
    assert len(children) == 1
    child = children[0]
    assert child["status"] == "active"
    assert child["due_date"] == (today + timedelta(days=3)).isoformat()
    assert child["recurrence_occurrence_index"] == 2
    assert child["postpone_count"] == 0

    # 4. Uncomplete parent -> returns obsolete_next_task_id pointing to active child
    reopen = client.post(f"/api/v1/tasks/{parent['id']}/complete")
    assert reopen.status_code == 200
    reopen_data = reopen.json()
    assert reopen_data["status"] == "active"
    assert reopen_data["obsolete_next_task_id"] == child["id"]

    # 5. Completing child (occurrence_index == 2 == max_occurrences) does NOT spawn occurrence 3
    comp_child = client.post(f"/api/v1/tasks/{child['id']}/complete")
    assert comp_child.status_code == 200
    all_after = client.get("/api/v1/tasks?view=all").json()
    grandchildren = [t for t in all_after if t["recurrence_parent_id"] == child["id"]]
    assert grandchildren == []


def test_recurring_task_create_patch_complete_and_uncomplete(client):
    today = _today()
    areas = client.get("/api/v1/areas").json()
    home_id = areas[0]["id"]

    # Create recurring task without due_date -> auto-computes first occurrence & sets active
    res = client.post(
        "/api/v1/tasks",
        json={
            "title": "Bere acqua",
            "recurrence_rule": {"frequency": "daily"},
        },
    )
    assert res.status_code == 201
    t1 = res.json()
    assert t1["due_date"] == today.isoformat()
    assert t1["status"] == "active"
    assert t1["recurrence_rule"]["label"] == "Ogni giorno"
    assert t1["recurrence_occurrence_index"] == 1

    # Patch recurrence_rule -> normalizes, then clear with None
    patched = client.patch(
        f"/api/v1/tasks/{t1['id']}",
        json={"recurrence_rule": {"frequency": "weekly"}},
    )
    assert patched.status_code == 200
    assert patched.json()["recurrence_rule"]["weekdays"] == [today.weekday()]

    cleared = client.patch(
        f"/api/v1/tasks/{t1['id']}",
        json={"recurrence_rule": None},
    )
    assert cleared.status_code == 200
    assert cleared.json()["recurrence_rule"] is None

    # Complete overdue recurring task -> next due_date computed from today, not overdue date
    overdue_date = (today - timedelta(days=5)).isoformat()
    res_rec = client.post(
        "/api/v1/tasks",
        json={
            "title": "Report",
            "due_date": overdue_date,
            "priority": 2,
            "estimated_minutes": 15,
            "area_id": home_id,
            "recurrence_rule": {"frequency": "daily", "interval": 2, "max_occurrences": 2},
        },
    )
    assert res_rec.status_code == 201
    parent = res_rec.json()

    comp_parent = client.post(f"/api/v1/tasks/{parent['id']}/complete")
    assert comp_parent.status_code == 200
    assert comp_parent.json()["status"] == "done"

    all_tasks = client.get("/api/v1/tasks?view=all").json()
    children = [t for t in all_tasks if t["recurrence_parent_id"] == parent["id"]]
    assert len(children) == 1
    child = children[0]
    assert child["status"] == "active"
    assert child["due_date"] == (today + timedelta(days=2)).isoformat()
    assert child["recurrence_occurrence_index"] == 2
    assert child["postpone_count"] == 0
    assert child["priority"] == 2
    assert child["estimated_minutes"] == 15
    assert child["area_id"] == home_id

    # Uncomplete parent while child is active -> obsolete_next_task_id points to child
    uncomp_parent = client.post(f"/api/v1/tasks/{parent['id']}/complete")
    assert uncomp_parent.status_code == 200
    assert uncomp_parent.json()["status"] == "active"
    assert uncomp_parent.json()["obsolete_next_task_id"] == child["id"]

    # Completing child (index 2 == max_occurrences 2) -> no 3rd task created
    comp_child = client.post(f"/api/v1/tasks/{child['id']}/complete")
    assert comp_child.status_code == 200
    assert comp_child.json()["status"] == "done"
    all_after = client.get("/api/v1/tasks?view=all").json()
    assert [t for t in all_after if t["recurrence_parent_id"] == child["id"]] == []


def test_global_task_sorting_and_completed_view_order(client):
    today = _today()
    tomorrow = (today + timedelta(days=1)).isoformat()
    today_iso = today.isoformat()

    def create(title: str, **payload) -> dict:
        res = client.post("/api/v1/tasks", json={"title": title, **payload})
        assert res.status_code == 201
        return res.json()

    # Create in scrambled order relative to expected global sort:
    # 1. due_date ASC (nulls last)
    # 2. due_time ASC (nulls last)
    # 3. priority ASC
    # 4. estimated_minutes ASC (nulls last)
    # 5. created_at DESC (tie-breaker)
    create("nodate-p1", priority=1, status="active")
    create("tomorrow-p1", due_date=tomorrow, priority=1)
    create("today-p4", due_date=today_iso, priority=4)
    create("today-p2-none-est", due_date=today_iso, priority=2)
    create("today-p2-30m", due_date=today_iso, priority=2, estimated_minutes=30)
    create("today-p2-10m-notime", due_date=today_iso, priority=2, estimated_minutes=10)
    create(
        "today-p1-1400",
        due_date=today_iso,
        priority=1,
        estimated_minutes=5,
        due_time="14:00:00",
    )
    create(
        "today-p3-0900",
        due_date=today_iso,
        priority=3,
        estimated_minutes=60,
        due_time="09:00:00",
    )
    create("today-p3-tie-older", due_date=today_iso, priority=3, estimated_minutes=20)
    create("today-p3-tie-newer", due_date=today_iso, priority=3, estimated_minutes=20)

    expected_all = [
        "today-p3-0900",
        "today-p1-1400",
        "today-p2-10m-notime",
        "today-p2-30m",
        "today-p2-none-est",
        "today-p3-tie-newer",
        "today-p3-tie-older",
        "today-p4",
        "tomorrow-p1",
        "nodate-p1",
    ]

    all_titles = [t["title"] for t in client.get("/api/v1/tasks?view=all").json()]
    assert all_titles == expected_all

    # Other non-completed views (e.g., view=today, default view=None) share the same global sort
    today_titles = [t["title"] for t in client.get("/api/v1/tasks?view=today").json()]
    assert today_titles == [
        "today-p3-0900",
        "today-p1-1400",
        "today-p2-10m-notime",
        "today-p2-30m",
        "today-p2-none-est",
        "today-p3-tie-newer",
        "today-p3-tie-older",
        "today-p4",
    ]
    default_titles = [t["title"] for t in client.get("/api/v1/tasks").json()]
    assert default_titles == expected_all

    # Completed view preserves completed_at DESC, updated_at DESC ordering
    comp_first = create("comp-first-p1", due_date=today_iso, priority=1)
    comp_second = create("comp-second-p4", due_date=tomorrow, priority=4)
    assert client.post(f"/api/v1/tasks/{comp_first['id']}/complete").status_code == 200
    assert client.post(f"/api/v1/tasks/{comp_second['id']}/complete").status_code == 200

    completed_titles = [t["title"] for t in client.get("/api/v1/tasks?view=completed").json()]
    assert completed_titles == ["comp-second-p4", "comp-first-p1"]


def test_upcoming_view_optional_date_range(client):
    today = _today()
    past_week = (today - timedelta(days=5)).isoformat()
    in_3_days = (today + timedelta(days=3)).isoformat()
    in_10_days = (today + timedelta(days=10)).isoformat()
    in_14_days = (today + timedelta(days=14)).isoformat()
    in_20_days = (today + timedelta(days=20)).isoformat()

    client.post("/api/v1/tasks", json={"title": "Past task", "due_date": past_week})
    client.post("/api/v1/tasks", json={"title": "This week", "due_date": in_3_days})
    client.post("/api/v1/tasks", json={"title": "Next week 10", "due_date": in_10_days})
    client.post("/api/v1/tasks", json={"title": "Next week 14", "due_date": in_14_days})
    client.post("/api/v1/tasks", json={"title": "Far future", "due_date": in_20_days})
    done_task = client.post(
        "/api/v1/tasks", json={"title": "Done next week", "due_date": in_10_days}
    ).json()
    assert client.post(f"/api/v1/tasks/{done_task['id']}/complete").status_code == 200

    # Default upcoming (no start_date / end_date) still returns today..today+7
    default_titles = [t["title"] for t in client.get("/api/v1/tasks?view=upcoming").json()]
    assert default_titles == ["This week"]

    # Custom future range beyond today+7
    future_res = client.get(
        f"/api/v1/tasks?view=upcoming&start_date={in_10_days}&end_date={in_14_days}"
    )
    assert future_res.status_code == 200
    assert [t["title"] for t in future_res.json()] == ["Next week 10", "Next week 14"]

    # Custom past range
    past_res = client.get(
        f"/api/v1/tasks?view=upcoming&start_date={past_week}&end_date={today.isoformat()}"
    )
    assert past_res.status_code == 200
    assert [t["title"] for t in past_res.json()] == ["Past task"]


def test_quick_add_multiword_project_and_default_context(client):
    areas = client.get("/api/v1/areas").json()
    lavoro_id = next(a["id"] for a in areas if a["slug"] == "lavoro")

    proj_res = client.post(
        "/api/v1/projects",
        json={"name": "AI Governance", "area_id": lavoro_id},
    )
    assert proj_res.status_code == 201
    proj_id = proj_res.json()["id"]

    # 1. Unquoted multi-word project tag
    r1 = client.post(
        "/api/v1/tasks/quick-add",
        json={"text": "Implementare la funzionalità X #AI Governance"},
    )
    assert r1.status_code == 201
    t1 = r1.json()["task"]
    assert t1["title"] == "Implementare la funzionalità X"
    assert t1["project_id"] == proj_id
    assert t1["area_id"] == lavoro_id
    assert t1["status"] == "active"

    # 2. Default project context
    r2 = client.post(
        "/api/v1/tasks/quick-add",
        json={"text": "Task nel progetto", "default_project_id": proj_id},
    )
    assert r2.status_code == 201
    t2 = r2.json()["task"]
    assert t2["project_id"] == proj_id
    assert t2["area_id"] == lavoro_id
    assert t2["status"] == "active"

    # 3. Default waiting_for / someday_maybe context
    r3 = client.post(
        "/api/v1/tasks/quick-add",
        json={"text": "Attesa risposta", "default_status": "waiting_for"},
    )
    assert r3.status_code == 201
    assert r3.json()["task"]["status"] == "waiting_for"

    r4 = client.post(
        "/api/v1/tasks/quick-add",
        json={"text": "Idea futura", "default_status": "someday_maybe"},
    )
    assert r4.status_code == 201
    assert r4.json()["task"]["status"] == "someday_maybe"

    # 4. Default due_date (Oggi view)
    today_str = _today().isoformat()
    r5 = client.post(
        "/api/v1/tasks/quick-add",
        json={"text": "Task di oggi", "default_due_date": today_str},
    )
    assert r5.status_code == 201
    assert r5.json()["task"]["due_date"] == today_str
    assert r5.json()["task"]["status"] == "active"
