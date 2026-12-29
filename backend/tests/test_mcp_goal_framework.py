from __future__ import annotations

import json
import uuid
from datetime import date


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


def _create_pat(client, name: str = "Goal Framework MCP", scope: str = "read write") -> str:
    res = client.post("/api/v1/mcp/tokens", json={"name": name, "scope": scope})
    assert res.status_code == 201
    return res.json()["token"]


def test_mcp_annual_plan_framework_fields_and_readonly_safety(client):
    rw_token = _create_pat(client, name="RW", scope="read write")
    ro_token = _create_pat(client, name="RO", scope="read")

    # Read-only get_annual_plan on non-existent year must not fail or create DB row
    ro_plan = _call_tool(client, ro_token, "get_annual_plan", {"year": 2031})
    assert ro_plan["id"] is None
    assert ro_plan["year"] == 2031
    assert ro_plan["wishes"] == []
    assert ro_plan["non_negotiables"] == []
    assert ro_plan["guidelines"] == {
        "work": None,
        "emotional": None,
        "finances": None,
        "health": None,
    }

    # Read-only get_annual_plan_one_pager must work safely
    ro_pager = _call_tool(client, ro_token, "get_annual_plan_one_pager", {"year": 2031})
    assert ro_pager["year"] == 2031
    assert "markdown" in ro_pager
    assert "readiness_checklist" in ro_pager
    assert "learnn_ai_prompt" in ro_pager

    # Create a habit to link in non_negotiables
    habit = _call_tool(
        client,
        rw_token,
        "create_habit",
        {"title": "No schermi dopo le 22", "cadence_type": "daily", "target_value": 1},
    )
    habit_id = habit["id"]

    # Read-only cannot write
    err = _call_tool_expect_error(
        client,
        ro_token,
        "update_annual_plan",
        {"year": 2027, "top_lessons": ["Meno è meglio"]},
    )
    assert "write" in err.lower() or "read" in err.lower()

    # Update annual plan with all new framework fields
    updated = _call_tool(
        client,
        rw_token,
        "update_annual_plan",
        {
            "year": 2027,
            "year_title": "Anno della Chiarezza",
            "wishes": [
                {"id": "w1", "text": "Lanciare il prodotto", "motivation": 9, "plus_one": "Focus"}
            ],
            "retrospective_areas": {
                "work": {
                    "rating": 4,
                    "went_well": "Spedito v2",
                    "went_wrong": "Troppi meeting",
                    "lesson": "Proteggi le mattine",
                }
            },
            "top_lessons": ["Proteggi le mattine", "Un obiettivo per volta"],
            "obstacles": [
                {
                    "id": "o1",
                    "title": "Stancchezza serale",
                    "trigger": "Dopo le 19",
                    "countermeasure": "Niente task critici la sera",
                    "tool": "Itera",
                }
            ],
            "anti_failure_rule": {
                "rule": "Mai compiti importanti la sera",
                "start_date": "2027-01-04",
                "days": [{"day": 1, "respected": True, "note": "Ok"}],
            },
            "principles_list": ["Semplicità", "Continuità"],
            "non_negotiables": [
                {
                    "id": "nn1",
                    "rule": "Spegni schermi alle 22",
                    "reason": "Sonno profondo",
                    "habit_id": habit_id,
                }
            ],
            "guidelines": {
                "work": "Deep work 9-12",
                "health": "3 allenamenti/settimana",
            },
        },
    )
    assert updated["year_title"] == "Anno della Chiarezza"
    assert len(updated["wishes"]) == 1
    assert updated["retrospective_areas"]["work"]["rating"] == 4
    assert updated["top_lessons"] == ["Proteggi le mattine", "Un obiettivo per volta"]
    assert updated["obstacles"][0]["title"] == "Stancchezza serale"
    assert updated["anti_failure_rule"]["rule"] == "Mai compiti importanti la sera"
    assert updated["principles_list"] == ["Semplicità", "Continuità"]
    assert updated["non_negotiables"][0]["habit_summary"]["id"] == habit_id
    assert updated["guidelines"]["work"] == "Deep work 9-12"

    # clear_fields on new fields
    cleared = _call_tool(
        client,
        rw_token,
        "update_annual_plan",
        {
            "year": 2027,
            "clear_fields": ["anti_failure_rule", "wishes", "top_lessons", "guidelines"],
        },
    )
    assert cleared["anti_failure_rule"] is None
    assert cleared["wishes"] == []
    assert cleared["top_lessons"] == []
    assert cleared["guidelines"] == {
        "work": None,
        "emotional": None,
        "finances": None,
        "health": None,
    }


def test_mcp_goals_domino_someday_reorder_link_task_and_quarter_review(client):
    rw_token = _create_pat(client, name="RW2", scope="read write")
    ro_token = _create_pat(client, name="RO2", scope="read")

    # Create two goals: g1 as domino, g2 as someday
    g1 = _call_tool(
        client,
        rw_token,
        "create_goal",
        {
            "title": "Obiettivo Domino 1",
            "year": 2027,
            "quarter_number": 1,
            "is_domino": True,
            "smart_actions": [
                {
                    "id": "sa1",
                    "text": "Scrivere specifica tecnica",
                    "completed": False,
                    "due_date": "2027-01-20",
                    "estimated_hours": 3.5,
                    "is_specific_measurable": True,
                    "is_realistic": True,
                }
            ],
        },
    )
    assert g1["is_domino"] is True
    assert g1["smart_actions"][0]["estimated_hours"] == 3.5

    g2 = _call_tool(
        client,
        rw_token,
        "create_goal",
        {
            "title": "Obiettivo Someday",
            "year": 2027,
            "status": "someday",
        },
    )
    assert g2["status"] == "someday"

    someday_list = _call_tool(client, rw_token, "list_goals", {"year": 2027, "status": "someday"})
    assert [g["id"] for g in someday_list] == [g2["id"]]

    # Promote g2 to active + is_domino=True -> must clear is_domino on g1
    g2_updated = _call_tool(
        client,
        rw_token,
        "update_goal",
        {"goal_id": g2["id"], "status": "active", "is_domino": True},
    )
    assert g2_updated["is_domino"] is True
    g1_after = _call_tool(client, rw_token, "get_goal", {"goal_id": g1["id"]})
    assert g1_after["is_domino"] is False

    # Reorder goals
    reordered = _call_tool(
        client,
        rw_token,
        "reorder_goals",
        {"goal_ids": [g2["id"], g1["id"]]},
    )
    assert [g["id"] for g in reordered] == [g2["id"], g1["id"]]
    assert reordered[0]["priority_order"] == 0
    assert reordered[1]["priority_order"] == 1

    # Link SMART action to a new Task
    linked = _call_tool(
        client,
        rw_token,
        "link_smart_action_to_task",
        {"goal_id": g1["id"], "action_id": "sa1"},
    )
    task_id = linked["task"]["id"]
    assert linked["task"]["title"] == "Scrivere specifica tecnica"
    assert linked["task"]["estimated_minutes"] == 210
    assert linked["goal"]["smart_actions"][0]["linked_task_id"] == task_id

    # Toggle SMART action completed via update_goal -> syncs linked Task to done
    g1_done = _call_tool(
        client,
        rw_token,
        "update_goal",
        {
            "goal_id": g1["id"],
            "smart_actions": [
                {
                    "id": "sa1",
                    "text": "Scrivere specifica tecnica",
                    "completed": True,
                    "due_date": "2027-01-20",
                    "estimated_hours": 3.5,
                    "is_specific_measurable": True,
                    "is_realistic": True,
                    "linked_task_id": task_id,
                }
            ],
        },
    )
    assert g1_done["smart_actions"][0]["completed"] is True
    tasks = _call_tool(client, rw_token, "list_tasks", {"view": "completed"})
    assert any(t["id"] == task_id and t["status"] == "done" for t in tasks)

    # Link another SMART action to an existing task
    existing_task = _call_tool(client, rw_token, "create_task", {"title": "Task esistente"})
    _call_tool(
        client,
        rw_token,
        "update_goal",
        {
            "goal_id": g2["id"],
            "smart_actions": [{"id": "sa2", "text": "Azione 2", "completed": False}],
        },
    )
    linked2 = _call_tool(
        client,
        rw_token,
        "link_smart_action_to_task",
        {"goal_id": g2["id"], "action_id": "sa2", "task_id": existing_task["id"]},
    )
    assert linked2["task"]["id"] == existing_task["id"]
    assert linked2["goal"]["smart_actions"][0]["linked_task_id"] == existing_task["id"]

    # Update quarter with new fields
    q1 = _call_tool(
        client,
        rw_token,
        "update_quarter",
        {
            "year": 2027,
            "quarter_number": 1,
            "theme": "Fondamenta",
            "primary_goal_id": g1["id"],
            "micro_goals": [{"id": "mg1", "text": "Pubblicare MVP", "metric": "1 release"}],
            "weekly_hours_budget": 8.0,
            "review_date": "2027-03-28",
        },
    )
    assert q1["primary_goal_id"] == g1["id"]
    assert q1["weekly_hours_budget"] == 8.0
    assert q1["review_date"] == "2027-03-28"
    assert len(q1["micro_goals"]) == 1

    # Update quarterly review and apply goal moves (move g1 to Q2)
    q1_rev = _call_tool(
        client,
        rw_token,
        "update_quarterly_review",
        {
            "year": 2027,
            "quarter_number": 1,
            "status": "completed",
            "free_writing": "Buon trimestre nel complesso",
            "goal_assessments": [
                {
                    "goal_id": g1["id"],
                    "outcome": "partial",
                    "obstacles": "Tempo limitato",
                    "next_action": "Completare in Q2",
                    "moved_to_quarter": 2,
                }
            ],
            "wins": ["MVP pronto", "Zero burnout"],
            "challenges": ["Stime ottimistiche"],
            "feelings_and_title_check": "Allineato al titolo",
            "mentors_and_vision": "Più focus sul core",
            "apply_goal_moves": True,
        },
    )
    assert q1_rev["quarterly_review"]["status"] == "completed"
    assert q1_rev["quarterly_review"]["wins"] == ["MVP pronto", "Zero burnout"]
    g1_moved = _call_tool(client, rw_token, "get_goal", {"goal_id": g1["id"]})
    assert g1_moved["quarter_number"] == 2

    # One-pager reflects everything
    pager = _call_tool(client, rw_token, "get_annual_plan_one_pager", {"year": 2027})
    assert pager["domino_goal"]["id"] == g2["id"]
    assert "# Il mio 2027" in pager["markdown"]

    # Read-only cannot call write tools
    _call_tool_expect_error(
        client, ro_token, "reorder_goals", {"goal_ids": [g1["id"]]}
    )
    _call_tool_expect_error(
        client, ro_token, "link_smart_action_to_task", {"goal_id": g1["id"], "action_id": "sa1"}
    )
    _call_tool_expect_error(
        client, ro_token, "update_quarterly_review", {"quarter_number": 1, "year": 2027}
    )

    # Weekly review snapshot includes active_quarter_focus cleanly
    snap = _call_tool(client, rw_token, "get_weekly_review", {"action": "snapshot"})
    assert "active_quarter_focus" in snap


def test_mcp_goals_validation_errors(client):
    token = _create_pat(client)
    err = _call_tool_expect_error(
        client,
        token,
        "update_annual_plan",
        {"year": 2027, "wishes": [{"id": "w1", "text": "Bad", "motivation": 99}]},
    )
    assert "Invalid" in err or "motivation" in err
    assert uuid.UUID is not None and date is not None
