import json
import uuid
from datetime import timedelta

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
from app.services.ai_context import build_gtd_context
from app.services.habits import today_local


def _mcp_headers(token: str) -> dict[str, str]:
    return {
        "Authorization": f"Bearer {token}",
        "Accept": "application/json, text/event-stream",
        "Content-Type": "application/json",
    }


def _mcp_rpc(client, token: str, method: str, params: dict | None = None, req_id: int = 1) -> dict:
    payload: dict = {"jsonrpc": "2.0", "id": req_id, "method": method}
    if params is not None:
        payload["params"] = params
    res = client.post("/mcp", headers=_mcp_headers(token), json=payload)
    assert res.status_code == 200, f"Unexpected HTTP {res.status_code}: {res.text}"
    return res.json()


def _parse_tool_result(rpc_body: dict) -> dict | list:
    assert "result" in rpc_body, f"Expected result, got: {rpc_body}"
    result = rpc_body["result"]
    assert not result.get("isError"), f"Tool returned error: {result}"
    if "structuredContent" in result and result["structuredContent"] is not None:
        sc = result["structuredContent"]
        if isinstance(sc, dict) and set(sc.keys()) == {"result"}:
            return sc["result"]
        return sc
    content = result.get("content") or []
    assert content, f"Empty tool content: {result}"
    return json.loads(content[0]["text"])


def _call_tool(client, token: str, name: str, arguments: dict | None = None) -> dict | list:
    return _parse_tool_result(
        _mcp_rpc(
            client,
            token,
            "tools/call",
            {"name": name, "arguments": arguments or {}},
        )
    )


def _create_pat(client, name: str = "Habits MCP Client", scope: str = "read write") -> str:
    res = client.post("/api/v1/mcp/tokens", json={"name": name, "scope": scope})
    assert res.status_code == 201
    return res.json()["token"]


def test_weekly_review_snapshot_includes_habit_summary(client, db_session):
    today = today_local()
    # Use a completed past ISO week so all 7 days are evaluated without future-day capping ambiguity
    current_monday = today - timedelta(days=today.weekday())
    week_start = current_monday - timedelta(days=7)
    week_end = week_start + timedelta(days=6)

    # 1. Daily boolean habit: completed 5 out of 7 days
    daily_habit = Habit(
        title="Meditazione",
        icon="brain",
        color="#10b981",
        cadence_type=HabitCadence.DAILY.value,
        metric_type=HabitMetricType.BOOLEAN.value,
        direction=HabitDirection.AT_LEAST.value,
        target_value=1.0,
        status=HabitStatus.ACTIVE.value,
        start_date=week_start - timedelta(days=7),
    )
    # 2. Weekly quantity habit: 2/3 workouts completed -> in_progress / missed (past week -> missed)
    weekly_habit = Habit(
        title="Palestra",
        icon="dumbbell",
        color="#3b82f6",
        cadence_type=HabitCadence.WEEKLY.value,
        metric_type=HabitMetricType.COUNT.value,
        direction=HabitDirection.AT_LEAST.value,
        target_value=3.0,
        unit="sessioni",
        status=HabitStatus.ACTIVE.value,
        start_date=week_start - timedelta(days=7),
    )
    # 3. Daily limit (at_most) habit: <= 2 coffees/day, exceeded on 1 day (logged 3)
    limit_habit = Habit(
        title="Caffè max 2",
        icon="coffee",
        color="#f59e0b",
        cadence_type=HabitCadence.DAILY.value,
        metric_type=HabitMetricType.COUNT.value,
        direction=HabitDirection.AT_MOST.value,
        target_value=2.0,
        unit="caffè",
        status=HabitStatus.ACTIVE.value,
        start_date=week_start - timedelta(days=7),
    )
    # 4. Paused habit during the entire review week
    paused_habit = Habit(
        title="Corsa (in pausa)",
        icon="footprints",
        color="#8b5cf6",
        cadence_type=HabitCadence.DAILY.value,
        metric_type=HabitMetricType.BOOLEAN.value,
        direction=HabitDirection.AT_LEAST.value,
        target_value=1.0,
        status=HabitStatus.PAUSED.value,
        paused_intervals=[{"start": week_start.isoformat(), "end": None}],
        start_date=week_start - timedelta(days=7),
    )
    db_session.add_all([daily_habit, weekly_habit, limit_habit, paused_habit])
    db_session.flush()

    for i in range(5):
        db_session.add(
            HabitLog(
                habit_id=daily_habit.id,
                log_date=week_start + timedelta(days=i),
                log_type=HabitLogType.ENTRY.value,
                value=1.0,
                source=HabitLogSource.MANUAL.value,
            )
        )
    db_session.add(
        HabitLog(
            habit_id=weekly_habit.id,
            log_date=week_start + timedelta(days=1),
            log_type=HabitLogType.ENTRY.value,
            value=2.0,
            source=HabitLogSource.MANUAL.value,
        )
    )
    for i in range(7):
        db_session.add(
            HabitLog(
                habit_id=limit_habit.id,
                log_date=week_start + timedelta(days=i),
                log_type=HabitLogType.ENTRY.value,
                value=3.0 if i == 2 else 1.0,
                source=HabitLogSource.MANUAL.value,
            )
        )
    db_session.commit()

    review_res = client.post(
        "/api/v1/weekly-reviews/current",
        json={"reference_date": week_start.isoformat()},
    )
    assert review_res.status_code == 200
    review_id = review_res.json()["id"]

    snap_res = client.get(f"/api/v1/weekly-reviews/{review_id}/snapshot")
    assert snap_res.status_code == 200
    snapshot = snap_res.json()

    summary = snapshot["habit_summary"]
    assert summary is not None
    assert summary["week_start_date"] == week_start.isoformat()
    assert summary["week_end_date"] == week_end.isoformat()
    assert summary["active_habits_count"] == 3

    by_title = {item["title"]: item for item in summary["items"]}
    assert set(by_title.keys()) == {"Meditazione", "Palestra", "Caffè max 2", "Corsa (in pausa)"}

    med = by_title["Meditazione"]
    assert med["completed_periods"] == 5
    assert med["scheduled_periods"] == 7
    assert med["week_value"] == 5.0
    assert med["week_target"] == 7.0
    assert med["adherence_pct"] == round((5 / 7) * 100, 1)
    assert med["streak_unit"] == "days"

    gym = by_title["Palestra"]
    assert gym["completed_periods"] == 0
    assert gym["scheduled_periods"] == 1
    assert gym["week_value"] == 2.0
    assert gym["week_target"] == 3.0
    assert gym["adherence_pct"] == round((2 / 3) * 100, 1)
    assert gym["status"] == "missed"
    assert gym["streak_unit"] == "weeks"

    coffee = by_title["Caffè max 2"]
    assert coffee["completed_periods"] == 6
    assert coffee["scheduled_periods"] == 7
    assert coffee["week_value"] == 9.0
    assert coffee["week_target"] == 14.0
    assert coffee["status"] == "exceeded"

    paused = by_title["Corsa (in pausa)"]
    assert paused["status"] == "paused"
    assert paused["scheduled_periods"] == 0
    assert paused["adherence_pct"] == 0.0

    # Overall adherence averages non-paused habits
    expected_overall = round(
        (med["adherence_pct"] + gym["adherence_pct"] + coffee["adherence_pct"]) / 3, 1
    )
    assert summary["overall_adherence_pct"] == expected_overall


def test_build_gtd_context_includes_habits_and_task_annotation(client, db_session):
    today = today_local()
    areas = client.get("/api/v1/areas").json()
    area_id = areas[0]["id"]
    project = client.post(
        "/api/v1/projects", json={"name": "Routine Mattutina", "area_id": area_id}
    ).json()

    # Habit with missed yesterday (freezeable) and linked project
    habit = Habit(
        title="Lettura 20m",
        icon="book",
        color="#10b981",
        cadence_type=HabitCadence.DAILY.value,
        metric_type=HabitMetricType.QUANTITY.value,
        direction=HabitDirection.AT_LEAST.value,
        target_value=20.0,
        unit="min",
        status=HabitStatus.ACTIVE.value,
        freeze_allowance_per_month=2,
        start_date=today - timedelta(days=3),
        linked_project_id=uuid.UUID(project["id"]),
    )
    db_session.add(habit)
    db_session.flush()

    # Streak of 2 days (today-3, today-2), missed yesterday (today-1) -> freezeable
    db_session.add_all(
        [
            HabitLog(
                habit_id=habit.id,
                log_date=today - timedelta(days=3),
                log_type=HabitLogType.ENTRY.value,
                value=20.0,
                source=HabitLogSource.MANUAL.value,
            ),
            HabitLog(
                habit_id=habit.id,
                log_date=today - timedelta(days=2),
                log_type=HabitLogType.ENTRY.value,
                value=20.0,
                source=HabitLogSource.MANUAL.value,
            ),
        ]
    )
    db_session.commit()

    # Task linked to this habit
    client.post(
        "/api/v1/tasks",
        json={
            "title": "Leggere 20 minuti prima di dormire",
            "status": "active",
            "due_date": today.isoformat(),
            "habit_id": str(habit.id),
        },
    )

    ctx = build_gtd_context(db_session)
    assert "## Abitudini Attive" in ctx
    assert "Lettura 20m" in ctx
    assert "20.0" in ctx or "20" in ctx
    assert "min" in ctx
    assert "Routine Mattutina" in ctx
    assert "freeze" in ctx.lower()
    assert "[Abitudine: Lettura 20m]" in ctx

    ctx_no_habits = build_gtd_context(db_session, include_habits=False)
    assert "## Abitudini Attive" not in ctx_no_habits


def test_mcp_habits_read_and_write_tools_and_permissions(client):
    read_token = _create_pat(client, name="ReadOnly", scope="read")
    write_token = _create_pat(client, name="ReadWrite", scope="read write")

    # 1. Read-only token cannot call write habit tools
    denied = _mcp_rpc(
        client,
        read_token,
        "tools/call",
        {"name": "create_habit", "arguments": {"title": "Acqua 2L"}},
    )
    assert denied["result"]["isError"] is True

    # 2. Create habit via MCP
    created = _call_tool(
        client,
        write_token,
        "create_habit",
        {
            "title": "Bere Acqua",
            "cadence_type": "daily",
            "metric_type": "quantity",
            "direction": "at_least",
            "target_value": 2.0,
            "unit": "L",
            "freeze_allowance_per_month": 2,
        },
    )
    habit_id = created["id"]
    assert created["title"] == "Bere Acqua"
    assert created["today_status"] == "pending"

    # 3. list_habits works with read-only token
    listed = _call_tool(client, read_token, "list_habits", {"status": "active"})
    assert len(listed) == 1
    assert listed[0]["id"] == habit_id

    # 4. log_habit with source=mcp and increment mode
    logged_1 = _call_tool(
        client,
        write_token,
        "log_habit",
        {"habit_id": habit_id, "value": 1.0, "mode": "increment", "note": "mattina"},
    )
    assert logged_1["log"]["source"] == "mcp"
    assert logged_1["habit"]["today_value"] == 1.0
    assert logged_1["habit"]["today_status"] == "partial"

    logged_2 = _call_tool(
        client,
        write_token,
        "log_habit",
        {"habit_id": habit_id, "value": 1.0, "mode": "increment"},
    )
    assert logged_2["habit"]["today_value"] == 2.0
    assert logged_2["habit"]["today_status"] == "completed"

    # 5. get_habit_history works with read-only token
    today = today_local()
    history = _call_tool(
        client,
        read_token,
        "get_habit_history",
        {
            "habit_id": habit_id,
            "start_date": (today - timedelta(days=6)).isoformat(),
            "end_date": today.isoformat(),
        },
    )
    assert len(history["cells"]) == 7
    assert len(history["logs"]) == 1
    assert history["logs"][0]["value"] == 2.0

    # 6. get_overview includes habits_today
    overview = _call_tool(client, read_token, "get_overview")
    assert "habits_today" in overview
    assert overview["habits_today"]["due_today_count"] == 1
    assert overview["habits_today"]["completed_today_count"] == 1
    assert overview["habits_today"]["habits"][0]["title"] == "Bere Acqua"

    # 7. update_habit (pause then resume)
    paused = _call_tool(
        client,
        write_token,
        "update_habit",
        {"habit_id": habit_id, "status": "paused"},
    )
    assert paused["status"] == "paused"

    resumed = _call_tool(
        client,
        write_token,
        "update_habit",
        {"habit_id": habit_id, "status": "active"},
    )
    assert resumed["status"] == "active"


def test_mcp_freeze_habit_streak_and_task_sync(client):
    token = _create_pat(client)
    today = today_local()
    yesterday = today - timedelta(days=1)

    habit = _call_tool(
        client,
        token,
        "create_habit",
        {
            "title": "Scrittura",
            "cadence_type": "daily",
            "metric_type": "boolean",
            "start_date": (today - timedelta(days=3)).isoformat(),
        },
    )
    habit_id = habit["id"]

    # Freeze yesterday
    frozen = _call_tool(
        client,
        token,
        "freeze_habit_streak",
        {"habit_id": habit_id, "log_date": yesterday.isoformat(), "note": "viaggio"},
    )
    assert frozen["freeze_log"]["log_type"] == "freeze"
    assert frozen["freeze_log"]["note"] == "viaggio"
    assert frozen["habit"]["freezes_used_this_month"] == 1

    # Create task linked to habit via MCP create_task
    task = _call_tool(
        client,
        token,
        "create_task",
        {"title": "Scrivere 500 parole", "status": "active", "habit_id": habit_id},
    )
    assert task["habit_id"] == habit_id
    assert task["habit_title"] == "Scrittura"
    task_id = task["id"]

    # Complete task via MCP update_task(status="done") -> syncs habit log
    done_task = _call_tool(
        client,
        token,
        "update_task",
        {"task_id": task_id, "status": "done"},
    )
    assert done_task["status"] == "done"

    habits_after_done = _call_tool(client, token, "list_habits", {"status": "active"})
    assert habits_after_done[0]["today_status"] == "completed"
    assert habits_after_done[0]["today_has_task_log"] is True

    # Reopen task via MCP update_task(status="active") -> removes task-sourced habit log
    reopened = _call_tool(
        client,
        token,
        "update_task",
        {"task_id": task_id, "status": "active"},
    )
    assert reopened["status"] == "active"

    habits_after_reopen = _call_tool(client, token, "list_habits", {"status": "active"})
    assert habits_after_reopen[0]["today_status"] == "pending"
    assert habits_after_reopen[0]["today_has_task_log"] is False


def test_mcp_delete_habit_log_removes_target_entry_and_preserves_others(client, db_session):
    token = _create_pat(client)
    ro_token = _create_pat(client, name="Readonly Habits MCP", scope="read")
    today = today_local()
    # Keep the surviving log inside the current ISO week even when run on Monday
    health_log_date = today if today.weekday() == 0 else today - timedelta(days=1)

    habit = _call_tool(
        client,
        token,
        "create_habit",
        {
            "title": "Allenamento almeno x3",
            "cadence_type": "weekly",
            "metric_type": "count",
            "target_value": 3.0,
            "unit": "volte",
            "start_date": (today - timedelta(days=7)).isoformat(),
        },
    )
    habit_id = habit["id"]

    # Insert an Apple Health log and an accidental manual log
    health_log = HabitLog(
        habit_id=uuid.UUID(habit_id),
        log_date=health_log_date,
        log_type=HabitLogType.ENTRY.value,
        value=1.0,
        source=HabitLogSource.APPLE_HEALTH.value,
    )
    manual_log = HabitLog(
        habit_id=uuid.UUID(habit_id),
        log_date=today,
        log_type=HabitLogType.ENTRY.value,
        value=1.0,
        source=HabitLogSource.MANUAL.value,
    )
    db_session.add_all([health_log, manual_log])
    db_session.commit()
    db_session.refresh(manual_log)

    # Read-only token must fail
    ro_res = _mcp_rpc(
        client,
        ro_token,
        "tools/call",
        {
            "name": "delete_habit_log",
            "arguments": {"habit_id": habit_id, "log_id": str(manual_log.id)},
        },
    )
    assert ro_res["result"]["isError"] is True

    # Delete the manual log via MCP
    deleted = _call_tool(
        client,
        token,
        "delete_habit_log",
        {"habit_id": habit_id, "log_id": str(manual_log.id)},
    )
    assert deleted["deleted_log_id"] == str(manual_log.id)
    assert deleted["habit"]["current_period_value"] == 1.0

    # History should still contain the Apple Health log
    history = _call_tool(client, token, "get_habit_history", {"habit_id": habit_id, "days": 7})
    assert len(history["logs"]) == 1
    assert history["logs"][0]["source"] == "apple_health"

    # Deleting again should return an error
    missing_res = _mcp_rpc(
        client,
        token,
        "tools/call",
        {
            "name": "delete_habit_log",
            "arguments": {"habit_id": habit_id, "log_id": str(manual_log.id)},
        },
    )
    assert missing_res["result"]["isError"] is True
