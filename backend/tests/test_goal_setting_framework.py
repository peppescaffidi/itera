from datetime import UTC, date, datetime, timedelta

from alembic.config import Config
from sqlalchemy import create_engine, inspect

from alembic import command


def test_alembic_0014_upgrade_and_downgrade(tmp_path):
    db_file = tmp_path / "alembic_0014.db"
    db_url = f"sqlite:///{db_file}"

    cfg = Config("alembic.ini")
    cfg.set_main_option("sqlalchemy.url", db_url)

    command.upgrade(cfg, "head")

    engine = create_engine(db_url)
    insp = inspect(engine)

    plan_cols = {c["name"] for c in insp.get_columns("annual_plans")}
    assert {
        "wishes",
        "retrospective_areas",
        "top_lessons",
        "obstacles",
        "anti_failure_rule",
        "principles_list",
        "non_negotiables",
        "guidelines",
    }.issubset(plan_cols)

    quarter_cols = {c["name"] for c in insp.get_columns("quarters")}
    assert {
        "primary_goal_id",
        "micro_goals",
        "weekly_hours_budget",
        "review_date",
        "quarterly_review",
    }.issubset(quarter_cols)

    goal_cols = {c["name"] for c in insp.get_columns("goals")}
    assert "is_domino" in goal_cols
    engine.dispose()

    command.downgrade(cfg, "0013_goal_outcome_fields")

    engine = create_engine(db_url)
    insp = inspect(engine)
    assert "is_domino" not in {c["name"] for c in insp.get_columns("goals")}
    assert "wishes" not in {c["name"] for c in insp.get_columns("annual_plans")}
    assert "primary_goal_id" not in {c["name"] for c in insp.get_columns("quarters")}
    engine.dispose()

    command.upgrade(cfg, "head")


def test_annual_plan_extended_fields_and_habit_enrichment(client):
    areas = client.get("/api/v1/areas").json()
    health_area_id = areas[0]["id"]

    # Create a habit to link in non_negotiables
    habit_res = client.post(
        "/api/v1/habits",
        json={
            "title": "Niente telefono prima delle 8",
            "cadence_type": "daily",
            "direction": "at_least",
            "target_value": 1,
        },
    )
    assert habit_res.status_code == 201
    habit_id = habit_res.json()["id"]

    upd = client.put(
        "/api/v1/annual-plans/2027",
        json={
            "year_title": "L'anno della Focus",
            "wishes": [
                {
                    "id": "w1",
                    "text": "Lanciare prodotto AI",
                    "motivation": 9,
                    "plus_one": "Con 100 utenti",
                }
            ],
            "retrospective_areas": {
                "work": {
                    "rating": 4,
                    "went_well": "Consegna puntuale",
                    "went_wrong": "Troppi meeting",
                    "lesson": "Proteggere la mattina",
                }
            },
            "top_lessons": ["Dire di no", "Dormire 8h", "Meno tool"],
            "obstacles": [
                {
                    "id": "o1",
                    "title": "Procrastinazione serale",
                    "trigger": "Dopo le 21",
                    "countermeasure": "Niente compiti importanti la sera",
                    "tool": "Itera",
                }
            ],
            "anti_failure_rule": {
                "rule": "Mai task complessi dopo le 20",
                "start_date": "2027-01-04",
                "days": [{"day": 1, "respected": True, "note": "Ok"}],
            },
            "principles_list": ["Chiarezza prima della velocità"],
            "non_negotiables": [
                {
                    "id": "nn1",
                    "rule": "Mattina senza social",
                    "area_id": health_area_id,
                    "reason": "Proteggere attenzione",
                    "habit_id": habit_id,
                }
            ],
            "guidelines": {
                "work": "Deep work 9-12",
                "emotional": "Journaling",
                "finances": "Risparmio 30%",
                "health": "Palestra 3x",
            },
        },
    )
    assert upd.status_code == 200
    data = upd.json()
    assert data["year_title"] == "L'anno della Focus"
    assert len(data["wishes"]) == 1
    assert data["wishes"][0]["motivation"] == 9
    assert data["retrospective_areas"]["work"]["rating"] == 4
    assert len(data["top_lessons"]) == 3
    assert data["anti_failure_rule"]["rule"] == "Mai task complessi dopo le 20"
    assert data["principles_list"] == ["Chiarezza prima della velocità"]
    assert data["guidelines"]["work"] == "Deep work 9-12"

    # Habit summary live enrichment
    nn = data["non_negotiables"][0]
    assert nn["habit_id"] == habit_id
    assert nn["habit_summary"] is not None
    assert nn["habit_summary"]["title"] == "Niente telefono prima delle 8"
    assert "current_streak" in nn["habit_summary"]
    assert "adherence_30d" in nn["habit_summary"]
    assert "today_status" in nn["habit_summary"]


def test_quarter_hours_domino_someday_reorder_and_delete(client, db_session):
    plan = client.get("/api/v1/annual-plans/2027").json()
    q1_id = plan["quarters"][0]["id"]
    q2_id = plan["quarters"][1]["id"]

    # Create 2 active goals in Q1 + 1 someday goal in Q1
    g1 = client.post(
        "/api/v1/goals",
        json={
            "title": "Goal Uno",
            "year": 2027,
            "quarter_id": q1_id,
            "is_domino": True,
            "smart_actions": [
                {
                    "id": "sa1",
                    "text": "Azione 1",
                    "completed": False,
                    "estimated_hours": 13.0,
                    "is_specific_measurable": True,
                    "is_realistic": True,
                }
            ],
        },
    ).json()
    assert g1["is_domino"] is True

    g2 = client.post(
        "/api/v1/goals",
        json={
            "title": "Goal Due",
            "year": 2027,
            "quarter_id": q1_id,
            "is_domino": True,  # Should clear g1.is_domino!
            "smart_actions": [
                {
                    "id": "sa2",
                    "text": "Azione 2",
                    "completed": False,
                    "estimated_hours": 13.0,
                }
            ],
        },
    ).json()
    assert g2["is_domino"] is True

    g1_refetched = client.get(f"/api/v1/goals/{g1['id']}").json()
    assert g1_refetched["is_domino"] is False

    g_someday = client.post(
        "/api/v1/goals",
        json={
            "title": "Imparare giapponese",
            "year": 2027,
            "quarter_id": q1_id,
            "status": "someday",
            "smart_actions": [{"id": "sa3", "text": "Corso", "estimated_hours": 50.0}],
        },
    ).json()
    assert g_someday["status"] == "someday"

    # Update Q1 metadata
    q1_upd = client.put(
        "/api/v1/annual-plans/2027/quarters/1",
        json={
            "theme": "Fondamenta",
            "primary_goal_id": g2["id"],
            "micro_goals": [
                {"id": "mg1", "text": "3 utenti beta", "metric": "3", "completed": False}
            ],
            "weekly_hours_budget": 4.0,
            "review_date": "2027-03-28",
        },
    )
    assert q1_upd.status_code == 200
    q1_data = q1_upd.json()
    assert q1_data["primary_goal_id"] == g2["id"]
    assert q1_data["goals_count"] == 2  # excludes someday!
    assert q1_data["total_smart_hours"] == 26.0  # 13 + 13 (excludes someday!)
    assert q1_data["weekly_hours_needed"] == 2.0  # 26 / 13
    assert q1_data["weekly_hours_budget"] == 4.0

    # Reorder goals
    reorder_res = client.post(
        "/api/v1/goals/reorder",
        json={"goal_ids": [g2["id"], g1["id"]]},
    )
    assert reorder_res.status_code == 200
    goals_list = client.get("/api/v1/goals?year=2027").json()
    orders = {g["id"]: g["priority_order"] for g in goals_list}
    assert orders[g2["id"]] == 0
    assert orders[g1["id"]] == 1

    # Quarterly review with apply_goal_moves=True
    rev_res = client.put(
        "/api/v1/annual-plans/2027/quarters/1/review",
        json={
            "status": "completed",
            "free_writing": "Buon trimestre",
            "goal_assessments": [
                {
                    "goal_id": g1["id"],
                    "outcome": "partial",
                    "obstacles": "Tempo",
                    "next_action": "Continuare in Q2",
                    "moved_to_quarter": 2,
                },
                {
                    "goal_id": g2["id"],
                    "outcome": "missed",
                    "moved_to_someday": True,
                },
            ],
            "wins": ["Win 1"],
            "challenges": ["Challenge 1"],
            "apply_goal_moves": True,
        },
    )
    assert rev_res.status_code == 200
    rev_q1 = rev_res.json()
    assert rev_q1["quarterly_review"]["status"] == "completed"
    assert rev_q1["quarterly_review"]["completed_at"] is not None

    g1_after = client.get(f"/api/v1/goals/{g1['id']}").json()
    assert g1_after["quarter_id"] == q2_id
    g2_after = client.get(f"/api/v1/goals/{g2['id']}").json()
    assert g2_after["status"] == "someday"

    # Delete g2 clears primary_goal_id on Q1
    del_res = client.delete(f"/api/v1/goals/{g2['id']}")
    assert del_res.status_code == 204
    plan_after = client.get("/api/v1/annual-plans/2027").json()
    assert plan_after["quarters"][0]["primary_goal_id"] is None


def test_bidirectional_smart_action_task_sync(client):
    areas = client.get("/api/v1/areas").json()
    lavoro_id = areas[1]["id"]

    goal = client.post(
        "/api/v1/goals",
        json={
            "title": "Lanciare MVP",
            "year": 2027,
            "area_id": lavoro_id,
            "smart_actions": [
                {
                    "id": "act-1",
                    "text": "Scrivere landing page",
                    "completed": False,
                    "due_date": "2027-01-20",
                    "estimated_hours": 2.5,
                }
            ],
        },
    ).json()
    goal_id = goal["id"]

    # 1. Link-task creates a new GTD Task
    link_res = client.post(
        f"/api/v1/goals/{goal_id}/smart-actions/act-1/link-task",
        json={},
    )
    assert link_res.status_code == 200
    payload = link_res.json()
    task_id = payload["task"]["id"]
    assert payload["task"]["title"] == "Scrivere landing page"
    assert payload["task"]["goal_id"] == goal_id
    assert payload["task"]["area_id"] == lavoro_id
    assert payload["task"]["estimated_minutes"] == 150
    assert payload["goal"]["smart_actions"][0]["linked_task_id"] == task_id

    # 2. Complete task via /complete -> syncs smart_action.completed = True
    c_res = client.post(f"/api/v1/tasks/{task_id}/complete")
    assert c_res.status_code == 200
    assert c_res.json()["status"] == "done"

    g_after = client.get(f"/api/v1/goals/{goal_id}").json()
    assert g_after["smart_actions"][0]["completed"] is True

    # 3. Reopen task via PATCH /tasks/{id} -> syncs smart_action.completed = False
    p_res = client.patch(f"/api/v1/tasks/{task_id}", json={"status": "active"})
    assert p_res.status_code == 200
    g_after2 = client.get(f"/api/v1/goals/{goal_id}").json()
    assert g_after2["smart_actions"][0]["completed"] is False

    # 4. Toggle smart_action.completed = True via PATCH /goals/{id} -> marks task done
    upd_goal = client.patch(
        f"/api/v1/goals/{goal_id}",
        json={
            "smart_actions": [
                {
                    "id": "act-1",
                    "text": "Scrivere landing page",
                    "completed": True,
                    "linked_task_id": task_id,
                }
            ]
        },
    )
    assert upd_goal.status_code == 200
    g_detail = client.get(f"/api/v1/goals/{goal_id}").json()
    t_after = next(t for t in g_detail["linked_tasks"] if t["id"] == task_id)
    assert t_after["status"] == "done"

    # 5. Delete task -> clears linked_task_id on smart_action
    del_t = client.delete(f"/api/v1/tasks/{task_id}")
    assert del_t.status_code == 204
    g_after3 = client.get(f"/api/v1/goals/{goal_id}").json()
    assert g_after3["smart_actions"][0]["linked_task_id"] is None


def test_one_pager_and_weekly_review_step9_snapshot(client, db_session):
    plan = client.get("/api/v1/annual-plans/2027").json()
    q1_id = plan["quarters"][0]["id"]
    areas = client.get("/api/v1/areas").json()
    work_area = areas[1]

    client.put(
        "/api/v1/annual-plans/2027",
        json={
            "year_title": "Anno 2027",
            "mission": "Costruire valore",
            "principles_list": ["Focus"],
            "top_lessons": ["Lezione 1"],
            "obstacles": [{"id": "o1", "title": "Distrazione", "countermeasure": "Blocca app"}],
            "anti_failure_rule": {"rule": "Niente social mattina", "days": []},
            "non_negotiables": [{"id": "n1", "rule": "Deep work"}],
        },
    )

    stale_ts = (datetime.now(UTC) - timedelta(days=20)).isoformat()
    fresh_ts = datetime.now(UTC).isoformat()

    g = client.post(
        "/api/v1/goals",
        json={
            "title": "Raggiungere 10k MRR",
            "year": 2027,
            "quarter_id": q1_id,
            "area_id": work_area["id"],
            "is_domino": True,
            "smart_actions": [
                {
                    "id": "stale-1",
                    "text": "Contattare 20 clienti",
                    "completed": False,
                    "estimated_hours": 10.0,
                    "created_at": stale_ts,
                    "updated_at": stale_ts,
                },
                {
                    "id": "fresh-1",
                    "text": "Aggiornare pricing",
                    "completed": False,
                    "estimated_hours": 3.0,
                    "created_at": fresh_ts,
                    "updated_at": fresh_ts,
                },
            ],
        },
    ).json()

    client.put(
        "/api/v1/annual-plans/2027/quarters/1",
        json={
            "theme": "Crescita",
            "primary_goal_id": g["id"],
            "weekly_hours_budget": 2.0,
            "micro_goals": [{"id": "m1", "text": "5 demo", "completed": False}],
        },
    )

    # One-pager JSON
    op_res = client.get("/api/v1/annual-plans/2027/one-pager")
    assert op_res.status_code == 200
    op_data = op_res.json()
    assert op_data["year"] == 2027
    assert op_data["domino_goal"]["id"] == g["id"]
    assert len(op_data["readiness_checklist"]) > 0
    assert "Raggiungere 10k MRR" in op_data["learnn_ai_prompt"]
    assert "Anno 2027" in op_data["markdown"]

    # One-pager markdown format
    op_md = client.get("/api/v1/annual-plans/2027/one-pager?format=markdown")
    assert op_md.status_code == 200
    ctype = op_md.headers["content-type"]
    assert "text/plain" in ctype or "text/markdown" in ctype
    assert "Anno 2027" in op_md.text

    # Weekly review snapshot active_quarter_focus
    rev_res = client.post("/api/v1/weekly-reviews/current", json={"reference_date": "2027-01-12"})
    # Note: if today < 2027-01-12, /current rejects future weeks; test with today's date instead!
    if rev_res.status_code == 422:
        today = date.today()
        rev_res = client.post(
            "/api/v1/weekly-reviews/current",
            json={"reference_date": today.isoformat()},
        )
        # Ensure plan for today.year exists with Q matching today
        target_q = (today.month - 1) // 3 + 1
        p_today = client.get(f"/api/v1/annual-plans/{today.year}").json()
        q_today_id = p_today["quarters"][target_q - 1]["id"]
        client.post(
            "/api/v1/goals",
            json={
                "title": "Goal Corrente",
                "year": today.year,
                "quarter_id": q_today_id,
                "is_domino": True,
                "smart_actions": [
                    {
                        "id": "stale-curr",
                        "text": "Azione ferma",
                        "completed": False,
                        "estimated_hours": 13.0,
                        "updated_at": stale_ts,
                    }
                ],
            },
        )

    assert rev_res.status_code == 200
    review_id = rev_res.json()["id"]
    snap = client.get(f"/api/v1/weekly-reviews/{review_id}/snapshot").json()
    focus = snap["active_quarter_focus"]
    assert focus is not None
    assert focus["stale_actions_count"] >= 1
    assert any(item["is_stale"] is True for item in focus["smart_actions"])
