from alembic.config import Config
from sqlalchemy import create_engine, inspect

from alembic import command
from app.services.ai_context import build_leisure_context


def test_alembic_0007_mcp_auth_tables_upgrade_and_downgrade(tmp_path):
    db_file = tmp_path / "alembic_0007.db"
    db_url = f"sqlite:///{db_file}"

    cfg = Config("alembic.ini")
    cfg.set_main_option("sqlalchemy.url", db_url)
    command.upgrade(cfg, "head")

    engine = create_engine(db_url)
    inspector = inspect(engine)
    tables = set(inspector.get_table_names())
    assert {"mcp_oauth_clients", "mcp_oauth_codes", "mcp_tokens"}.issubset(tables)

    token_cols = {c["name"] for c in inspector.get_columns("mcp_tokens")}
    assert {
        "id",
        "token_hash",
        "token_prefix",
        "token_type",
        "name",
        "client_id",
        "scope",
        "resource",
        "user_email",
        "expires_at",
        "last_used_at",
        "revoked_at",
        "created_at",
    }.issubset(token_cols)
    engine.dispose()

    command.downgrade(cfg, "0006_leisure_items")
    engine_down = create_engine(db_url)
    down_tables = set(inspect(engine_down).get_table_names())
    assert "mcp_oauth_clients" not in down_tables
    assert "mcp_oauth_codes" not in down_tables
    assert "mcp_tokens" not in down_tables
    assert "leisure_items" in down_tables
    engine_down.dispose()

    command.upgrade(cfg, "head")
    engine_reup = create_engine(db_url)
    assert {"mcp_oauth_clients", "mcp_oauth_codes", "mcp_tokens"}.issubset(
        set(inspect(engine_reup).get_table_names())
    )
    engine_reup.dispose()


def test_leisure_suggested_and_rejected_lifecycle(client, db_session):
    # Create normal active item
    normal = client.post(
        "/api/v1/leisure/items",
        json={"title": "Dune", "category": "book", "status": "to_consume"},
    )
    assert normal.status_code == 201

    # Create two suggested items
    s1 = client.post(
        "/api/v1/leisure/items",
        json={
            "title": "Hyperion",
            "category": "book",
            "status": "suggested",
            "creator": "Dan Simmons",
            "notes": "Consigliato perché hai amato Dune",
            "tags": ["sci-fi"],
        },
    )
    assert s1.status_code == 201
    s1_data = s1.json()
    assert s1_data["status"] == "suggested"
    assert s1_data["started_at"] is None
    assert s1_data["completed_at"] is None

    s2 = client.post(
        "/api/v1/leisure/items",
        json={
            "title": "Foundation",
            "category": "book",
            "status": "suggested",
            "creator": "Isaac Asimov",
        },
    )
    assert s2.status_code == 201
    s2_data = s2.json()

    # Counts keep suggested separate from active_total and history_total
    counts = client.get("/api/v1/leisure/counts").json()
    assert counts["suggested"] == 2
    assert counts["to_consume"] == 1
    assert counts["active_total"] == 1
    assert counts["history_total"] == 0

    # Views isolate suggested from active and history
    active_titles = [i["title"] for i in client.get("/api/v1/leisure/items?view=active").json()]
    history_titles = [i["title"] for i in client.get("/api/v1/leisure/items?view=history").json()]
    suggested_titles = [
        i["title"] for i in client.get("/api/v1/leisure/items?view=suggested").json()
    ]
    assert active_titles == ["Dune"]
    assert history_titles == []
    assert set(suggested_titles) == {"Hyperion", "Foundation"}

    # Approve s1 -> moves to to_consume
    approve_res = client.post(f"/api/v1/leisure/items/{s1_data['id']}/approve")
    assert approve_res.status_code == 200
    assert approve_res.json()["status"] == "to_consume"

    # Reject s2 -> moves to rejected (not in active, not in history, not in suggested)
    reject_res = client.post(f"/api/v1/leisure/items/{s2_data['id']}/reject")
    assert reject_res.status_code == 200
    assert reject_res.json()["status"] == "rejected"

    counts_after = client.get("/api/v1/leisure/counts").json()
    assert counts_after["suggested"] == 0
    assert counts_after["to_consume"] == 2
    assert counts_after["active_total"] == 2
    assert counts_after["history_total"] == 0

    assert set(i["title"] for i in client.get("/api/v1/leisure/items?view=active").json()) == {
        "Dune",
        "Hyperion",
    }
    assert client.get("/api/v1/leisure/items?view=history").json() == []
    assert client.get("/api/v1/leisure/items?view=suggested").json() == []

    # AI context includes rejected titles so future recommendations avoid them
    ctx = build_leisure_context(db_session)
    assert "Hyperion" in ctx
    assert "Foundation" in ctx
    assert "Scartati" in ctx

    # 409 on approve/reject for non-suggested items (preserves completed/in_progress timestamps)
    completed = client.post(
        "/api/v1/leisure/items",
        json={"title": "Finished Book", "category": "book", "status": "completed"},
    ).json()
    assert client.post(f"/api/v1/leisure/items/{completed['id']}/approve").status_code == 409
    assert client.post(f"/api/v1/leisure/items/{completed['id']}/reject").status_code == 409

    # 404 on missing id for approve/reject
    missing_id = "00000000-0000-0000-0000-000000000000"
    assert client.post(f"/api/v1/leisure/items/{missing_id}/approve").status_code == 404
    assert client.post(f"/api/v1/leisure/items/{missing_id}/reject").status_code == 404
