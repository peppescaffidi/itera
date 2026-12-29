import json
from datetime import UTC, datetime, timedelta

from app.models.calendar import CalendarConnection, CalendarEventCache
from app.services.url_metadata import UrlMetadata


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


def _create_pat(client, name: str = "Test MCP Client", scope: str = "read write") -> str:
    res = client.post("/api/v1/mcp/tokens", json={"name": name, "scope": scope})
    assert res.status_code == 201
    return res.json()["token"]


def test_mcp_endpoint_requires_auth_and_returns_www_authenticate(client):
    res = client.post(
        "/mcp",
        headers={"Accept": "application/json, text/event-stream"},
        json={"jsonrpc": "2.0", "id": 1, "method": "tools/list"},
    )
    assert res.status_code == 401
    www_auth = res.headers.get("www-authenticate", "")
    assert "Bearer" in www_auth
    assert "/.well-known/oauth-protected-resource" in www_auth


def test_mcp_initialize_list_tools_and_prompts(client):
    token = _create_pat(client)

    init_body = _mcp_rpc(
        client,
        token,
        "initialize",
        {
            "protocolVersion": "2025-03-26",
            "capabilities": {},
            "clientInfo": {"name": "pytest-client", "version": "1.0.0"},
        },
    )
    assert init_body["result"]["serverInfo"]["name"] == "Itera"

    tools_body = _mcp_rpc(client, token, "tools/list", req_id=2)
    tool_names = {t["name"] for t in tools_body["result"]["tools"]}
    expected_tools = {
        # Overview & Projects
        "get_overview",
        "list_areas_and_projects",
        "create_project",
        "update_project",
        "delete_project",
        # Tasks
        "list_tasks",
        "get_task_counts",
        "create_task",
        "quick_add_task",
        "update_task",
        "complete_task",
        "archive_task",
        "delete_task",
        # Annual Plans & Goals
        "get_annual_plan",
        "get_annual_plan_one_pager",
        "update_annual_plan",
        "update_quarter",
        "update_quarterly_review",
        "list_goals",
        "get_goal",
        "create_goal",
        "update_goal",
        "reorder_goals",
        "link_smart_action_to_task",
        "delete_goal",
        # Calendar
        "get_calendar_schedule",
        "manage_calendar",
        # Leisure & Podcasts
        "get_leisure_overview",
        "list_leisure_items",
        "get_leisure_item",
        "create_leisure_item",
        "suggest_leisure_items",
        "update_leisure_item",
        "update_leisure_profile",
        "promote_leisure_to_task",
        "delete_leisure_item",
        "sync_spotify_podcasts",
        "inspect_url",
        # Habits
        "list_habits",
        "get_habit",
        "get_habit_history",
        "create_habit",
        "update_habit",
        "log_habit",
        "delete_habit_log",
        "freeze_habit_streak",
        "create_task_from_habit",
        "delete_habit",
        # Weekly Reviews
        "get_weekly_review",
        "update_weekly_review",
        # Wiki
        "get_wiki_tree",
        "get_wiki_note",
        "save_wiki_note",
        "move_or_delete_wiki_note",
        "manage_wiki_folder",
        "manage_wiki_links",
        # Places & Visits
        "manage_places",
        "manage_location_visits",
        # Health
        "health_data",
    }
    from app.core.extensions import get_mcp_registrars

    if get_mcp_registrars():
        assert expected_tools.issubset(tool_names)
    else:
        assert expected_tools == tool_names

    prompts_body = _mcp_rpc(client, token, "prompts/list", req_id=3)
    prompt_names = {p["name"] for p in prompts_body["result"]["prompts"]}
    assert {"recommend_books", "add_course_from_url", "daily_briefing"} == prompt_names


def test_mcp_use_case_1_book_recommendations_and_approval_flow(client):
    token = _create_pat(client)

    # Seed taste profile, a completed book with review, an in-progress book, and a rejected book
    client.put(
        "/api/v1/leisure/profile",
        json={
            "bio_preferences": "Amo fantascienza filosofica e saggistica tech.",
            "favorite_tags": ["sci-fi", "ai"],
            "avoid_tags": ["horror"],
        },
    )
    client.post(
        "/api/v1/leisure/items",
        json={
            "title": "Dune",
            "category": "book",
            "status": "completed",
            "creator": "Frank Herbert",
            "rating": 5,
            "notes": "Worldbuilding incredibile, temi politici profondi.",
            "tags": ["sci-fi"],
        },
    )
    client.post(
        "/api/v1/leisure/items",
        json={
            "title": "Designing Data-Intensive Applications",
            "category": "book",
            "status": "in_progress",
            "creator": "Martin Kleppmann",
        },
    )
    rej = client.post(
        "/api/v1/leisure/items",
        json={"title": "Ready Player One", "category": "book", "status": "suggested"},
    ).json()
    client.post(f"/api/v1/leisure/items/{rej['id']}/reject")

    # 1. Chatbot calls get_leisure_overview(category='book')
    overview = _parse_tool_result(
        _mcp_rpc(
            client,
            token,
            "tools/call",
            {"name": "get_leisure_overview", "arguments": {"category": "book"}},
        )
    )
    assert overview["profile"]["bio_preferences"].startswith("Amo fantascienza")
    assert len(overview["completed"]) == 1
    assert overview["completed"][0]["rating"] == 5
    assert len(overview["in_progress"]) == 1
    assert [r["title"] for r in overview["rejected"]] == ["Ready Player One"]

    # 2. Chatbot calls suggest_leisure_items (with a duplicate & a rejected title mixed in)
    suggest_res = _parse_tool_result(
        _mcp_rpc(
            client,
            token,
            "tools/call",
            {
                "name": "suggest_leisure_items",
                "arguments": {
                    "items": [
                        {
                            "title": "Hyperion",
                            "category": "book",
                            "creator": "Dan Simmons",
                            "notes": "Match perfetto per chi ha amato Dune.",
                            "tags": ["sci-fi", "classic"],
                        },
                        {
                            "title": "Dune",
                            "category": "book",
                            "creator": "Frank Herbert",
                        },
                        {
                            "title": "Ready Player One",
                            "category": "book",
                        },
                    ]
                },
            },
        )
    )
    assert suggest_res["created_count"] == 1
    assert suggest_res["skipped_count"] == 2
    created_id = suggest_res["created"][0]["id"]
    assert suggest_res["created"][0]["status"] == "suggested"

    # 3. Appears in Itera 'suggested' queue and can be approved in UI API
    suggested_items = client.get("/api/v1/leisure/items?view=suggested").json()
    assert len(suggested_items) == 1
    assert suggested_items[0]["id"] == created_id

    approved = client.post(f"/api/v1/leisure/items/{created_id}/approve").json()
    assert approved["status"] == "to_consume"


def test_mcp_use_case_2_course_from_url_and_duplicate_guard(client, monkeypatch):
    token = _create_pat(client)

    async def fake_fetch_url_metadata(url: str) -> UrlMetadata:
        return UrlMetadata(
            url=url,
            final_url=url,
            title="Building Agentic Workflows",
            description="Practical course on MCP and tool-using agents.",
            creator="DeepLearning.AI",
            site_name="DeepLearning.AI",
            suggested_category="course",
            estimated_minutes=120,
            tags=["ai", "agents"],
        )

    monkeypatch.setattr("app.mcp.server.fetch_url_metadata", fake_fetch_url_metadata)

    # 1. Inspect URL
    meta = _parse_tool_result(
        _mcp_rpc(
            client,
            token,
            "tools/call",
            {
                "name": "inspect_url",
                "arguments": {"url": "https://www.deeplearning.ai/short-courses/agentic/"},
            },
        )
    )
    assert meta["ok"] is True
    assert meta["suggested_category"] == "course"
    assert meta["estimated_minutes"] == 120

    # 2. Fetch areas to link Studio
    areas = _parse_tool_result(
        _mcp_rpc(client, token, "tools/call", {"name": "list_areas_and_projects", "arguments": {}})
    )
    studio_area = next(a for a in areas if a["slug"] == "studio")

    # 3. Create course item prefilled
    created = _parse_tool_result(
        _mcp_rpc(
            client,
            token,
            "tools/call",
            {
                "name": "create_leisure_item",
                "arguments": {
                    "title": meta["title"],
                    "category": "course",
                    "status": "in_progress",
                    "creator": meta["creator"],
                    "url": meta["final_url"],
                    "estimated_minutes": meta["estimated_minutes"],
                    "notes": meta["description"],
                    "tags": meta["tags"],
                    "area_id": studio_area["id"],
                },
            },
        )
    )
    assert created["created"] is True
    assert created["item"]["status"] == "in_progress"
    assert created["item"]["area_name"] == studio_area["name"]

    # 4. Duplicate URL is caught gracefully
    dup = _parse_tool_result(
        _mcp_rpc(
            client,
            token,
            "tools/call",
            {
                "name": "create_leisure_item",
                "arguments": {
                    "title": "Different Title Same Link",
                    "category": "course",
                    "url": meta["final_url"],
                },
            },
        )
    )
    assert dup["created"] is False
    assert dup["duplicate_detected"] is True


def test_mcp_tasks_calendar_overview_and_read_only_guard(client, db_session):
    rw_token = _create_pat(client, name="RW Client", scope="read write")
    ro_token = _create_pat(client, name="RO Client", scope="read")

    # Seed calendar event for today
    now = datetime.now(UTC)
    conn = CalendarConnection(
        provider="google",
        email="user@example.com",
        encrypted_access_token="enc",
        encrypted_refresh_token="enc",
    )
    db_session.add(conn)
    db_session.flush()
    db_session.add(
        CalendarEventCache(
            connection_id=conn.id,
            external_event_id="ev-1",
            calendar_id="primary",
            title="Team Sync",
            start_at=now.replace(hour=10, minute=0, second=0, microsecond=0),
            end_at=now.replace(hour=11, minute=0, second=0, microsecond=0),
            is_all_day=False,
            status="confirmed",
        )
    )
    db_session.commit()

    # Create task via MCP
    task = _parse_tool_result(
        _mcp_rpc(
            client,
            rw_token,
            "tools/call",
            {
                "name": "create_task",
                "arguments": {
                    "title": "Preparare demo MCP",
                    "priority": 1,
                    "due_date": now.date().isoformat(),
                },
            },
        )
    )
    assert task["title"] == "Preparare demo MCP"
    assert task["status"] == "active"

    # Quick-add task via MCP
    qa = _parse_tool_result(
        _mcp_rpc(
            client,
            rw_token,
            "tools/call",
            {"name": "quick_add_task", "arguments": {"text": "Comprare caffè p2 #Home"}},
        )
    )
    assert qa["task"]["priority"] == 2

    # Update + complete + archive
    updated = _parse_tool_result(
        _mcp_rpc(
            client,
            rw_token,
            "tools/call",
            {"name": "update_task", "arguments": {"task_id": task["id"], "priority": 2}},
        )
    )
    assert updated["priority"] == 2

    done = _parse_tool_result(
        _mcp_rpc(
            client,
            rw_token,
            "tools/call",
            {"name": "complete_task", "arguments": {"task_id": task["id"]}},
        )
    )
    assert done["completed_task"]["status"] == "done"

    archived = _parse_tool_result(
        _mcp_rpc(
            client,
            rw_token,
            "tools/call",
            {"name": "archive_task", "arguments": {"task_id": qa["task"]["id"]}},
        )
    )
    assert archived["status"] == "archived"

    # Calendar schedule & overview
    sched = _parse_tool_result(
        _mcp_rpc(
            client,
            ro_token,
            "tools/call",
            {
                "name": "get_calendar_schedule",
                "arguments": {
                    "start_date": now.date().isoformat(),
                    "end_date": (now.date() + timedelta(days=1)).isoformat(),
                },
            },
        )
    )
    assert sched["connected"] is True
    assert len(sched["events"]) == 1
    assert sched["events"][0]["title"] == "Team Sync"

    overview = _parse_tool_result(
        _mcp_rpc(client, ro_token, "tools/call", {"name": "get_overview", "arguments": {}})
    )
    assert overview["calendar"]["connected"] is True

    # Read-only PAT cannot call write tools
    ro_write = _mcp_rpc(
        client,
        ro_token,
        "tools/call",
        {"name": "create_task", "arguments": {"title": "Should fail"}},
    )
    assert ro_write["result"]["isError"] is True
    assert "read scope" in ro_write["result"]["content"][0]["text"]

    # Global read_only blocks even RW token
    client.put("/api/v1/mcp/settings", json={"read_only": True})
    global_ro_write = _mcp_rpc(
        client,
        rw_token,
        "tools/call",
        {"name": "create_task", "arguments": {"title": "Should also fail"}},
    )
    assert global_ro_write["result"]["isError"] is True
    assert "read-only mode" in global_ro_write["result"]["content"][0]["text"]


def test_mcp_category_aware_duplicates_and_validation_resilience(client):
    token = _create_pat(client)

    # Create book "Dune", then movie "Dune" -> both should succeed (different categories)
    b = _parse_tool_result(
        _mcp_rpc(
            client,
            token,
            "tools/call",
            {"name": "create_leisure_item", "arguments": {"title": "Dune", "category": "book"}},
        )
    )
    assert b["created"] is True

    m = _parse_tool_result(
        _mcp_rpc(
            client,
            token,
            "tools/call",
            {"name": "create_leisure_item", "arguments": {"title": "Dune", "category": "movie"}},
        )
    )
    assert m["created"] is True

    # Invalid item in suggest_leisure_items is skipped cleanly without aborting valid items
    batch = _parse_tool_result(
        _mcp_rpc(
            client,
            token,
            "tools/call",
            {
                "name": "suggest_leisure_items",
                "arguments": {
                    "items": [
                        {"title": "Bad Cat Item", "category": "unknown_cat"},
                        {"title": "Snow Crash", "category": "book", "creator": "Neal Stephenson"},
                    ]
                },
            },
        )
    )
    assert batch["created_count"] == 1
    assert batch["skipped_count"] == 1
    assert batch["skipped"][0]["reason"].startswith("validation_error:")

    # Empty task_id raises clean ToolError instead of AssertionError
    bad_id = _mcp_rpc(
        client,
        token,
        "tools/call",
        {"name": "update_task", "arguments": {"task_id": ""}},
    )
    assert bad_id["result"]["isError"] is True
    assert "task_id is required" in bad_id["result"]["content"][0]["text"]


def test_mcp_goals_outcome_fields_statuses_and_get_goal(client):
    token = _create_pat(client)
    areas = client.get("/api/v1/areas").json()
    lavoro_id = areas[1]["id"]

    # create_goal with expected_outcome, outcome_notes, partial status
    created = _parse_tool_result(
        _mcp_rpc(
            client,
            token,
            "tools/call",
            {
                "name": "create_goal",
                "arguments": {
                    "title": "MCP Goal Upgrade",
                    "year": 2026,
                    "area_id": lavoro_id,
                    "status": "partial",
                    "target_value": 100,
                    "current_value": 60,
                    "expected_outcome": "Reach 100%",
                    "outcome_notes": "Reached 60%",
                },
            },
        )
    )
    goal_id = created["id"]
    assert created["status"] == "partial"
    assert created["expected_outcome"] == "Reach 100%"
    assert created["outcome_notes"] == "Reached 60%"

    # list_goals filtering by partial
    partial_list = _parse_tool_result(
        _mcp_rpc(
            client,
            token,
            "tools/call",
            {"name": "list_goals", "arguments": {"year": 2026, "status": "partial"}},
        )
    )
    assert len(partial_list) == 1
    assert partial_list[0]["id"] == goal_id

    # update_goal with failed status and clear_fields for outcome_notes
    updated = _parse_tool_result(
        _mcp_rpc(
            client,
            token,
            "tools/call",
            {
                "name": "update_goal",
                "arguments": {
                    "goal_id": goal_id,
                    "status": "failed",
                    "clear_fields": ["outcome_notes"],
                },
            },
        )
    )
    assert updated["status"] == "failed"
    assert updated["outcome_notes"] is None
    assert updated["expected_outcome"] == "Reach 100%"

    # Link project, task, habit, leisure item and fetch via get_goal
    proj = client.post(
        "/api/v1/projects",
        json={"name": "MCP Goal Proj", "area_id": lavoro_id, "goal_id": goal_id},
    ).json()
    task = client.post(
        "/api/v1/tasks",
        json={"title": "MCP Goal Task", "project_id": proj["id"]},
    ).json()
    habit = client.post(
        "/api/v1/habits",
        json={"title": "MCP Goal Habit", "goal_id": goal_id},
    ).json()
    leisure_res = client.post(
        "/api/v1/leisure/items",
        json={"title": "MCP Goal Book", "category": "book", "goal_id": goal_id},
    )
    assert leisure_res.status_code == 201
    leisure = leisure_res.json()

    detail = _parse_tool_result(
        _mcp_rpc(
            client,
            token,
            "tools/call",
            {"name": "get_goal", "arguments": {"goal_id": goal_id}},
        )
    )
    assert detail["id"] == goal_id
    assert len(detail["linked_projects"]) == 1
    assert detail["linked_projects"][0]["id"] == proj["id"]
    assert len(detail["linked_tasks"]) == 1
    assert detail["linked_tasks"][0]["id"] == task["id"]
    assert len(detail["linked_habits"]) == 1
    assert detail["linked_habits"][0]["id"] == habit["id"]
    assert len(detail["linked_leisure_items"]) == 1
    assert detail["linked_leisure_items"][0]["id"] == leisure["id"]
