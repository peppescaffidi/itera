from __future__ import annotations

import json
from datetime import UTC, date, datetime, timedelta

from app.models.calendar import CalendarConnection
from app.models.media_connection import MediaConnection
from app.schemas.location import PlaceSearchResultOut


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


def _call_tool(client, token: str, name: str, arguments: dict | None = None) -> dict | list:
    body = _mcp_rpc(client, token, "tools/call", {"name": name, "arguments": arguments or {}})
    assert "result" in body, f"Expected result, got: {body}"
    result = body["result"]
    assert not result.get("isError"), f"Tool {name} returned error: {result}"
    if "structuredContent" in result and result["structuredContent"] is not None:
        sc = result["structuredContent"]
        if isinstance(sc, dict) and set(sc.keys()) == {"result"}:
            return sc["result"]
        return sc
    content = result.get("content") or []
    assert content, f"Empty tool content: {result}"
    return json.loads(content[0]["text"])


def _call_tool_expect_error(client, token: str, name: str, arguments: dict | None = None) -> str:
    body = _mcp_rpc(client, token, "tools/call", {"name": name, "arguments": arguments or {}})
    result = body["result"]
    assert result.get("isError"), f"Expected error for {name}, got: {result}"
    content = result.get("content") or []
    return content[0]["text"] if content else ""


def _create_pat(client, name: str = "Parity Test Client", scope: str = "read write") -> str:
    res = client.post("/api/v1/mcp/tokens", json={"name": name, "scope": scope})
    assert res.status_code == 201
    return res.json()["token"]


def test_mcp_projects_annual_plans_and_goals_crud(client):
    token = _create_pat(client)
    areas = _call_tool(client, token, "list_areas_and_projects")
    assert len(areas) > 0
    area_id = areas[0]["id"]

    # Annual plan & quarter
    plan = _call_tool(client, token, "get_annual_plan", {"year": 2026})
    assert plan["year"] == 2026
    assert len(plan["quarters"]) == 4

    updated_plan = _call_tool(
        client,
        token,
        "update_annual_plan",
        {
            "year": 2026,
            "year_title": "Year of Leverage",
            "mission": "Build durable systems",
            "retrospective": {"wins": "Shipped Itera"},
        },
    )
    assert updated_plan["year_title"] == "Year of Leverage"
    assert updated_plan["retrospective"]["wins"] == "Shipped Itera"

    updated_q = _call_tool(
        client,
        token,
        "update_quarter",
        {"year": 2026, "quarter_number": 4, "theme": "Scale MCP", "notes": "Full parity"},
    )
    assert updated_q["theme"] == "Scale MCP"
    assert updated_q["notes"] == "Full parity"

    # Goal CRUD + clear_fields + safe delete
    goal = _call_tool(
        client,
        token,
        "create_goal",
        {
            "title": "Read 24 books",
            "year": 2026,
            "quarter_number": 4,
            "area_id": area_id,
            "target_value": 24,
            "current_value": 10,
            "unit": "books",
            "smart_actions": [{"id": "a1", "text": "Read 20 pages daily", "completed": False}],
        },
    )
    goal_id = goal["id"]
    assert goal["quarter_number"] == 4
    assert len(goal["smart_actions"]) == 1

    updated_goal = _call_tool(
        client,
        token,
        "update_goal",
        {
            "goal_id": goal_id,
            "current_value": 15,
            "clear_fields": ["unit"],
        },
    )
    assert updated_goal["current_value"] == 15
    assert updated_goal["unit"] is None

    goals_list = _call_tool(client, token, "list_goals", {"year": 2026, "area_id": area_id})
    assert any(g["id"] == goal_id and g["current_value"] == 15 for g in goals_list)

    # Project CRUD + archive + confirm-guarded delete
    proj = _call_tool(
        client,
        token,
        "create_project",
        {"name": "Itera MCP", "area_id": area_id, "goal_id": goal_id, "color": "#2563eb"},
    )
    proj_id = proj["id"]
    assert proj["goal_id"] == goal_id

    proj_u = _call_tool(
        client,
        token,
        "update_project",
        {
            "project_id": proj_id,
            "name": "Itera MCP v2",
            "is_archived": True,
            "clear_fields": ["color"],
        },
    )
    assert proj_u["name"] == "Itera MCP v2"
    assert proj_u["is_archived"] is True
    assert proj_u["color"] is None

    # Excluded by default when archived, included when include_archived=True
    active_areas = _call_tool(client, token, "list_areas_and_projects")
    assert all(p["id"] != proj_id for a in active_areas for p in a["projects"])
    all_areas = _call_tool(client, token, "list_areas_and_projects", {"include_archived": True})
    assert any(p["id"] == proj_id for a in all_areas for p in a["projects"])

    # Destructive deletes require confirm=True
    err = _call_tool_expect_error(client, token, "delete_project", {"project_id": proj_id})
    assert "confirm=True" in err
    del_proj = _call_tool(client, token, "delete_project", {"project_id": proj_id, "confirm": True})
    assert del_proj["deleted"] is True

    err = _call_tool_expect_error(client, token, "delete_goal", {"goal_id": goal_id})
    assert "confirm=True" in err
    del_goal = _call_tool(client, token, "delete_goal", {"goal_id": goal_id, "confirm": True})
    assert del_goal["deleted"] is True


def test_mcp_tasks_enhanced_filters_recurrence_clear_fields_and_delete(client):
    token = _create_pat(client)
    ro_token = _create_pat(client, name="RO", scope="read")

    # Parse preview works even in read-only mode
    preview = _call_tool(
        client,
        ro_token,
        "quick_add_task",
        {"text": "Comprare caffè p1 ~15m domani", "preview_only": True},
    )
    assert preview["preview"] is True
    assert preview["priority"] == 1
    assert preview["estimated_minutes"] == 15

    # Create task with recurrence and inline location
    task = _call_tool(
        client,
        token,
        "create_task",
        {
            "title": "Check mailbox",
            "due_date": "2026-12-25",
            "recurrence_rule": {"frequency": "weekly", "interval": 1},
            "location_name": "Post Office",
            "location_lat": 45.4642,
            "location_lng": 9.1900,
        },
    )
    tid = task["id"]
    assert task["recurrence_rule"]["frequency"] == "weekly"
    assert task["location_name"] == "Post Office"

    # Counts & has_location filter
    counts = _call_tool(client, token, "get_task_counts")
    assert counts["geolocated_open"] >= 1

    geo_tasks = _call_tool(client, token, "list_tasks", {"view": "all", "has_location": True})
    assert any(t["id"] == tid for t in geo_tasks)

    # Clear due_date, recurrence_rule, location
    cleared = _call_tool(
        client,
        token,
        "update_task",
        {"task_id": tid, "clear_fields": ["due_date", "recurrence_rule", "location"]},
    )
    assert cleared["due_date"] is None
    assert cleared["recurrence_rule"] is None
    assert cleared["location_lat"] is None

    unsched = _call_tool(client, token, "list_tasks", {"view": "unscheduled"})
    assert any(t["id"] == tid for t in unsched)

    # Delete requires confirm=True
    err = _call_tool_expect_error(client, token, "delete_task", {"task_id": tid})
    assert "confirm=True" in err
    deleted = _call_tool(client, token, "delete_task", {"task_id": tid, "confirm": True})
    assert deleted["deleted"] is True


def test_mcp_habits_and_leisure_parity_extensions(client, monkeypatch):
    token = _create_pat(client)

    # Habit: get_habit, create_task_from_habit, delete_habit
    habit = _call_tool(
        client,
        token,
        "create_habit",
        {"title": "Deep Work", "cadence_type": "daily", "target_value": 1},
    )
    hid = habit["id"]
    linked_task = _call_tool(
        client, token, "create_task_from_habit", {"habit_id": hid, "priority": 2}
    )
    assert linked_task["habit_id"] == hid
    assert linked_task["recurrence_rule"]["frequency"] == "daily"

    detail = _call_tool(client, token, "get_habit", {"habit_id": hid})
    assert len(detail["linked_tasks"]) == 1

    err = _call_tool_expect_error(client, token, "delete_habit", {"habit_id": hid})
    assert "confirm=True" in err
    assert (
        _call_tool(client, token, "delete_habit", {"habit_id": hid, "confirm": True})["deleted"]
        is True
    )

    # Leisure: get_leisure_item, update category/clear_fields, delete, podcast status
    created = _call_tool(
        client,
        token,
        "create_leisure_item",
        {
            "title": "Dune",
            "category": "book",
            "energy_level": "high",
            "estimated_minutes": 60,
            "creator": "Frank Herbert",
        },
    )
    iid = created["item"]["id"]
    fetched = _call_tool(client, token, "get_leisure_item", {"item_id": iid})
    assert fetched["title"] == "Dune"

    filtered = _call_tool(
        client,
        token,
        "list_leisure_items",
        {"energy_level": "high", "max_minutes": 90},
    )
    assert any(x["id"] == iid for x in filtered)

    updated = _call_tool(
        client,
        token,
        "update_leisure_item",
        {"item_id": iid, "category": "movie", "clear_fields": ["creator"]},
    )
    assert updated["category"] == "movie"
    assert updated["creator"] is None

    pod_status = _call_tool(client, token, "sync_spotify_podcasts", {"status_only": True})
    assert "spotify" in pod_status and "apple_podcasts" in pod_status

    err = _call_tool_expect_error(client, token, "delete_leisure_item", {"item_id": iid})
    assert "confirm=True" in err
    assert (
        _call_tool(client, token, "delete_leisure_item", {"item_id": iid, "confirm": True})[
            "deleted"
        ]
        is True
    )


def test_mcp_calendar_manage_status_and_sync(client, db_session, monkeypatch):
    token = _create_pat(client)

    status_before = _call_tool(client, token, "manage_calendar", {"action": "status"})
    assert status_before["connected"] is False

    conn = CalendarConnection(
        provider="google",
        email="user@example.com",
        encrypted_access_token="enc",
        encrypted_refresh_token="enc",
        selected_calendar_ids=["primary"],
    )
    db_session.add(conn)
    db_session.commit()

    async def fake_sync(db, connection, tz_name="Europe/Rome"):
        connection.last_synced_at = datetime.now(UTC)
        db.commit()
        return 3

    monkeypatch.setattr("app.mcp.tools.calendar.sync_calendar_events", fake_sync)

    synced = _call_tool(client, token, "manage_calendar", {"action": "sync"})
    assert synced["synced_events"] == 3

    selected = _call_tool(
        client,
        token,
        "manage_calendar",
        {"action": "select_calendars", "selected_calendar_ids": ["primary", "work@example.com"]},
    )
    assert "work@example.com" in selected["selected_calendar_ids"]


def test_mcp_spotify_manual_sync(client, db_session, monkeypatch):
    token = _create_pat(client)
    conn = MediaConnection(
        provider="spotify",
        display_name="User Spotify",
        email="user@spotify.test",
        encrypted_access_token="enc",
        encrypted_refresh_token="enc",
    )
    db_session.add(conn)
    db_session.commit()

    status = _call_tool(client, token, "sync_spotify_podcasts", {"status_only": True})
    assert status["spotify"]["connected"] is True
    assert status["spotify"]["display_name"] == "User Spotify"

    async def fake_spotify_sync(db, if_stale=False):
        return {"synced": True, "created": 2, "updated": 1, "skipped_fresh": False}

    monkeypatch.setattr("app.mcp.tools.leisure.run_spotify_sync", fake_spotify_sync)
    res = _call_tool(client, token, "sync_spotify_podcasts", {"if_stale": False})
    assert res["synced"] is True
    assert res["created"] == 2


def test_mcp_weekly_review_full_flow(client):
    token = _create_pat(client)

    review = _call_tool(client, token, "get_weekly_review", {"action": "current"})
    rid = review["id"]
    assert review["status"] == "in_progress"

    snap = _call_tool(client, token, "get_weekly_review", {"action": "snapshot", "review_id": rid})
    assert snap["review_id"] == rid
    assert "annual_goals" in snap

    updated = _call_tool(
        client,
        token,
        "update_weekly_review",
        {
            "review_id": rid,
            "checklist_state": {"inbox_zero": True},
            "went_well": "Shipped MCP parity",
            "weekly_goals": [{"id": "wg1", "text": "Finish tests", "completed": True}],
            "complete": True,
        },
    )
    assert updated["status"] == "completed"
    assert updated["went_well"] == "Shipped MCP parity"
    assert updated["checklist_state"]["inbox_zero"] is True
    first_completed_at = updated["completed_at"]
    assert first_completed_at is not None

    recompleted = _call_tool(
        client,
        token,
        "update_weekly_review",
        {"review_id": rid, "complete": True},
    )
    assert recompleted["completed_at"] == first_completed_at

    reviews = _call_tool(client, token, "get_weekly_review", {"action": "list"})
    assert any(r["id"] == rid for r in reviews)


def test_mcp_weekly_review_future_week_rejected_and_goal_notes_targeted_update(client):
    token = _create_pat(client)
    future_ref = (date.today() + timedelta(days=14)).isoformat()

    err_current = _call_tool_expect_error(
        client,
        token,
        "get_weekly_review",
        {"action": "current", "reference_date": future_ref},
    )
    assert "future week" in err_current.lower()

    err_snapshot = _call_tool_expect_error(
        client,
        token,
        "get_weekly_review",
        {"action": "snapshot", "reference_date": future_ref},
    )
    assert "future week" in err_snapshot.lower()

    review = _call_tool(client, token, "get_weekly_review", {"action": "current"})
    rid = review["id"]

    updated = _call_tool(
        client,
        token,
        "update_weekly_review",
        {
            "review_id": rid,
            "weekly_goals": [
                {
                    "id": "wg1",
                    "text": "Ship parity",
                    "completed": False,
                    "notes": "Waiting on tests",
                },
                {"id": "wg2", "text": "Keep intact", "completed": True},
            ],
        },
    )
    assert updated["weekly_goals"][0]["notes"] == "Waiting on tests"

    targeted = _call_tool(
        client,
        token,
        "update_weekly_review",
        {
            "review_id": rid,
            "goal_id": "wg1",
            "goal_completed": True,
            "goal_notes": "  All green  ",
        },
    )
    assert targeted["weekly_goals"][0]["completed"] is True
    assert targeted["weekly_goals"][0]["notes"] == "All green"
    assert targeted["weekly_goals"][1]["completed"] is True

    cleared = _call_tool(
        client,
        token,
        "update_weekly_review",
        {
            "review_id": rid,
            "goal_id": "wg1",
            "clear_fields": ["goal_notes"],
        },
    )
    assert cleared["weekly_goals"][0]["completed"] is True
    assert cleared["weekly_goals"][0]["notes"] is None

    err_missing = _call_tool_expect_error(
        client,
        token,
        "update_weekly_review",
        {"review_id": rid, "goal_id": "missing-id", "goal_completed": True},
    )
    assert "not found" in err_missing.lower()

    err_combined = _call_tool_expect_error(
        client,
        token,
        "update_weekly_review",
        {
            "review_id": rid,
            "goal_id": "wg1",
            "weekly_goals": [{"id": "wg1", "text": "X", "completed": True}],
        },
    )
    assert "combine" in err_combined.lower() or "goal_id" in err_combined.lower()

    err_no_goal_id = _call_tool_expect_error(
        client,
        token,
        "update_weekly_review",
        {"review_id": rid, "goal_completed": True},
    )
    assert "goal_id" in err_no_goal_id.lower()


def test_mcp_wiki_notes_folders_and_entity_links(client):
    token = _create_pat(client)

    # Create folder & note
    folder = _call_tool(
        client, token, "manage_wiki_folder", {"action": "create", "path": "Projects/Itera"}
    )
    assert folder["path"] == "Projects/Itera"

    note = _call_tool(
        client,
        token,
        "save_wiki_note",
        {
            "path": "Projects/Itera/Architecture.md",
            "content": "# Architecture\n\nTags: #mcp #design\n",
            "create_only": True,
        },
    )
    assert note["path"] == "Projects/Itera/Architecture.md"
    etag = note["etag"]

    # Read & search tree
    tree = _call_tool(client, token, "get_wiki_tree", {"q": "Architecture"})
    assert any(n["path"] == "Projects/Itera/Architecture.md" for n in tree["notes"])

    # Today's daily note
    daily = _call_tool(client, token, "get_wiki_note", {"today_daily": True})
    assert daily["is_today_daily"] is True

    # Link note to a task
    task = _call_tool(client, token, "create_task", {"title": "Document MCP"})
    link = _call_tool(
        client,
        token,
        "manage_wiki_links",
        {
            "action": "add",
            "note_path": "Projects/Itera/Architecture.md",
            "entity_type": "task",
            "entity_id": task["id"],
        },
    )
    linked = _call_tool(
        client,
        token,
        "manage_wiki_links",
        {"action": "list_by_entity", "entity_type": "task", "entity_id": task["id"]},
    )
    assert len(linked) == 1 and linked[0]["note_path"] == "Projects/Itera/Architecture.md"

    # Update with etag, move, then remove link and confirm-guarded delete
    saved = _call_tool(
        client,
        token,
        "save_wiki_note",
        {
            "path": "Projects/Itera/Architecture.md",
            "content": "# Architecture v2\n",
            "expected_etag": etag,
        },
    )
    assert "v2" in saved["content"]

    moved = _call_tool(
        client,
        token,
        "move_or_delete_wiki_note",
        {
            "action": "move",
            "path": "Projects/Itera/Architecture.md",
            "destination_path": "Projects/Itera/Design.md",
        },
    )
    assert moved["path"] == "Projects/Itera/Design.md"

    _call_tool(client, token, "manage_wiki_links", {"action": "remove", "link_id": link["id"]})

    err = _call_tool_expect_error(
        client,
        token,
        "move_or_delete_wiki_note",
        {"action": "delete", "path": "Projects/Itera/Design.md"},
    )
    assert "confirm=True" in err

    deleted = _call_tool(
        client,
        token,
        "move_or_delete_wiki_note",
        {"action": "delete", "path": "Projects/Itera/Design.md", "confirm": True},
    )
    assert deleted["deleted"] is True


def test_mcp_places_geocoding_and_location_visits(client, monkeypatch):
    token = _create_pat(client)

    async def fake_search_places(q, lat=None, lng=None, limit=6):
        return (
            "photon",
            [
                PlaceSearchResultOut(
                    provider="photon",
                    name="Duomo di Milano",
                    address="Piazza del Duomo, Milano",
                    latitude=45.4642,
                    longitude=9.1900,
                )
            ],
        )

    monkeypatch.setattr("app.mcp.tools.places.search_places", fake_search_places)

    search_res = _call_tool(client, token, "manage_places", {"action": "search", "q": "Duomo"})
    assert search_res["provider"] == "photon"
    assert len(search_res["results"]) == 1

    place = _call_tool(
        client,
        token,
        "manage_places",
        {
            "action": "create",
            "name": "Supermercato",
            "latitude": 45.4642,
            "longitude": 9.1900,
            "radius_meters": 200,
        },
    )
    pid = place["id"]

    # Create task at place and check in
    task = _call_tool(client, token, "create_task", {"title": "Buy milk", "place_id": pid})
    checkin = _call_tool(
        client,
        token,
        "manage_location_visits",
        {"action": "checkin", "latitude": 45.4642, "longitude": 9.1900},
    )
    assert checkin["matched_count"] >= 1
    visit_id = checkin["pending_visits"][0]["id"]

    pending = _call_tool(client, token, "manage_location_visits", {"action": "list_pending"})
    assert pending["total_pending_tasks"] >= 1

    resolved = _call_tool(
        client,
        token,
        "manage_location_visits",
        {
            "action": "resolve",
            "visit_id": visit_id,
            "resolution": "complete",
            "followup": {"title": "Put milk in fridge", "keep_location": False},
        },
    )
    assert resolved["visit"]["status"] == "completed"
    assert resolved["completed_task"]["id"] == task["id"]
    assert resolved["followup_task"]["title"] == "Put milk in fridge"

    # Delete place requires confirm=True
    err = _call_tool_expect_error(
        client, token, "manage_places", {"action": "delete", "place_id": pid}
    )
    assert "confirm=True" in err
    assert (
        _call_tool(
            client, token, "manage_places", {"action": "delete", "place_id": pid, "confirm": True}
        )["deleted"]
        is True
    )


def test_mcp_health_data(client):
    token = _create_pat(client)

    # Seed sleep & workout via health sync API
    today = date.today()
    now = datetime.now(UTC)
    res = client.post(
        "/api/v1/health/sync",
        json={
            "device_name": "iPhone Test",
            "sleep_nights": [
                {
                    "sleep_date": today.isoformat(),
                    "total_sleep_minutes": 450,
                    "external_id": "sleep-1",
                }
            ],
            "workouts": [
                {
                    "external_id": "wk-1",
                    "workout_date": today.isoformat(),
                    "activity_type": "running",
                    "activity_name": "Morning Run",
                    "started_at": (now - timedelta(minutes=40)).isoformat(),
                    "ended_at": now.isoformat(),
                    "duration_minutes": 40,
                }
            ],
        },
    )
    assert res.status_code == 200

    summary = _call_tool(client, token, "health_data", {"action": "summary", "days": 7})
    assert summary["workouts_total_count"] == 1
    assert summary["sleep_nights_total"] == 1

    sleeps = _call_tool(client, token, "health_data", {"action": "sleep"})
    assert len(sleeps) == 1

    workouts = _call_tool(client, token, "health_data", {"action": "workouts"})
    assert len(workouts) == 1

    updated_settings = _call_tool(
        client,
        token,
        "health_data",
        {"action": "update_settings", "min_workout_minutes": 25},
    )
    assert updated_settings["min_workout_minutes"] == 25
