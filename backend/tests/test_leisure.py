import json
import uuid
from datetime import UTC, datetime, timedelta

from alembic.config import Config
from sqlalchemy import create_engine, inspect

from alembic import command
from app.models.leisure import LeisureCategory, LeisureItem
from app.providers.base import ChatMessage, LLMResponse
from app.services.ai_context import build_gtd_context, build_leisure_context


def _configure_mock_ai(client) -> None:
    res = client.put(
        "/api/v1/settings/ai",
        json={"provider": "mock", "model": "mock-1", "temperature": 0.2},
    )
    assert res.status_code == 200


def test_alembic_0006_upgrade_and_downgrade(tmp_path):
    db_file = tmp_path / "alembic_0006.db"
    db_url = f"sqlite:///{db_file}"

    cfg = Config("alembic.ini")
    cfg.set_main_option("sqlalchemy.url", db_url)
    command.upgrade(cfg, "head")

    engine = create_engine(db_url)
    inspector = inspect(engine)
    tables = set(inspector.get_table_names())
    assert "leisure_items" in tables

    cols = {c["name"] for c in inspector.get_columns("leisure_items")}
    assert {
        "id",
        "title",
        "category",
        "status",
        "creator",
        "url",
        "energy_level",
        "estimated_minutes",
        "progress_note",
        "rating",
        "notes",
        "tags",
        "area_id",
        "goal_id",
        "linked_task_id",
        "started_at",
        "completed_at",
        "created_at",
        "updated_at",
    }.issubset(cols)

    indexes = {idx["name"] for idx in inspector.get_indexes("leisure_items")}
    assert {
        "ix_leisure_items_category",
        "ix_leisure_items_status",
        "ix_leisure_items_energy_level",
        "ix_leisure_items_area_id",
        "ix_leisure_items_goal_id",
        "ix_leisure_items_linked_task_id",
    }.issubset(indexes)
    engine.dispose()

    command.downgrade(cfg, "0005_places_and_location_visits")
    engine_down = create_engine(db_url)
    assert "leisure_items" not in set(inspect(engine_down).get_table_names())
    engine_down.dispose()

    command.upgrade(cfg, "head")
    engine_reup = create_engine(db_url)
    assert "leisure_items" in set(inspect(engine_reup).get_table_names())
    engine_reup.dispose()


def test_leisure_crud_validation_and_timestamps(client):
    areas = client.get("/api/v1/areas").json()
    studio_id = areas[2]["id"]
    goal = client.post(
        "/api/v1/goals",
        json={"title": "Leggere 12 libri", "year": 2026, "area_id": studio_id},
    ).json()

    # Validation checks
    for bad_payload in (
        {"title": "   ", "category": "book"},
        {"title": "Test", "category": "invalid"},
        {"title": "Test", "category": "book", "rating": 6},
        {"title": "Test", "category": "book", "rating": 0},
        {"title": "Test", "category": "book", "estimated_minutes": 0},
    ):
        assert client.post("/api/v1/leisure/items", json=bad_payload).status_code == 422

    for missing_fk in (
        {"title": "Test", "category": "book", "area_id": str(uuid.uuid4())},
        {"title": "Test", "category": "book", "goal_id": str(uuid.uuid4())},
    ):
        assert client.post("/api/v1/leisure/items", json=missing_fk).status_code == 404

    # Create to_consume item with tag normalization and stripping
    res = client.post(
        "/api/v1/leisure/items",
        json={
            "title": "  Dune  ",
            "category": "book",
            "creator": "  Frank Herbert ",
            "url": " https://example.com/dune ",
            "energy_level": "medium",
            "estimated_minutes": 480,
            "tags": ["  Sci-Fi ", "sci-fi", "#Classic", "   ", "classic"],
            "area_id": studio_id,
            "goal_id": goal["id"],
            "notes": "  Capolavoro consigliato  ",
        },
    )
    assert res.status_code == 201
    item = res.json()
    assert item["title"] == "Dune"
    assert item["creator"] == "Frank Herbert"
    assert item["url"] == "https://example.com/dune"
    assert item["status"] == "to_consume"
    assert item["tags"] == ["sci-fi", "classic"]
    assert item["area_name"] == "Studio"
    assert item["goal_title"] == "Leggere 12 libri"
    assert item["started_at"] is None
    assert item["completed_at"] is None

    # Create directly in_progress -> auto-sets started_at
    in_prog = client.post(
        "/api/v1/leisure/items",
        json={
            "title": "Severance",
            "category": "series",
            "status": "in_progress",
            "progress_note": "S02E03",
        },
    ).json()
    assert in_prog["started_at"] is not None
    assert in_prog["completed_at"] is None

    # Create directly completed -> auto-sets completed_at
    done = client.post(
        "/api/v1/leisure/items",
        json={"title": "Arrival", "category": "movie", "status": "completed", "rating": 5},
    ).json()
    assert done["completed_at"] is not None

    # GET single item + 404
    assert client.get(f"/api/v1/leisure/items/{item['id']}").status_code == 200
    assert client.get(f"/api/v1/leisure/items/{uuid.uuid4()}").status_code == 404

    # PATCH transition: to_consume -> in_progress
    p1 = client.patch(
        f"/api/v1/leisure/items/{item['id']}",
        json={"status": "in_progress", "progress_note": "Pag. 120"},
    )
    assert p1.status_code == 200
    d1 = p1.json()
    assert d1["started_at"] is not None
    assert d1["completed_at"] is None
    started_at_val = d1["started_at"]

    # PATCH transition: in_progress -> completed (preserves started_at)
    p2 = client.patch(
        f"/api/v1/leisure/items/{item['id']}",
        json={"status": "completed", "rating": 5},
    )
    assert p2.status_code == 200
    d2 = p2.json()
    assert d2["started_at"] == started_at_val
    assert d2["completed_at"] is not None
    completed_at_val = d2["completed_at"]

    # Editing notes/rating on completed item preserves completed_at
    p3 = client.patch(
        f"/api/v1/leisure/items/{item['id']}",
        json={"rating": 4, "notes": "Finale epico"},
    )
    assert p3.status_code == 200
    assert p3.json()["completed_at"] == completed_at_val

    # Explicit null clearing on optional fields
    p_clear = client.patch(
        f"/api/v1/leisure/items/{item['id']}",
        json={
            "creator": None,
            "url": None,
            "energy_level": None,
            "estimated_minutes": None,
            "progress_note": None,
            "rating": None,
            "notes": None,
            "tags": [],
            "area_id": None,
            "goal_id": None,
        },
    )
    assert p_clear.status_code == 200
    cleared = p_clear.json()
    assert cleared["creator"] is None
    assert cleared["url"] is None
    assert cleared["energy_level"] is None
    assert cleared["estimated_minutes"] is None
    assert cleared["progress_note"] is None
    assert cleared["rating"] is None
    assert cleared["notes"] is None
    assert cleared["tags"] == []
    assert cleared["area_id"] is None
    assert cleared["area_name"] is None
    assert cleared["goal_id"] is None
    assert cleared["goal_title"] is None

    # Nulling required fields rejected with 422
    for field in ("title", "category", "status"):
        res_null = client.patch(f"/api/v1/leisure/items/{item['id']}", json={field: None})
        assert res_null.status_code == 422

    # Transition completed -> in_progress clears completed_at, keeps started_at
    p4 = client.patch(f"/api/v1/leisure/items/{item['id']}", json={"status": "in_progress"})
    assert p4.status_code == 200
    assert p4.json()["completed_at"] is None
    assert p4.json()["started_at"] == started_at_val

    # Transition in_progress -> to_consume clears started_at & completed_at
    p5 = client.patch(f"/api/v1/leisure/items/{item['id']}", json={"status": "to_consume"})
    assert p5.status_code == 200
    assert p5.json()["started_at"] is None
    assert p5.json()["completed_at"] is None

    # Delete item
    del_res = client.delete(f"/api/v1/leisure/items/{item['id']}")
    assert del_res.status_code == 204
    assert client.get(f"/api/v1/leisure/items/{item['id']}").status_code == 404


def test_leisure_listing_filters_ordering_and_counts(client, db_session):
    areas = client.get("/api/v1/areas").json()
    home_id = areas[0]["id"]
    studio_id = areas[2]["id"]

    t_old = client.post(
        "/api/v1/leisure/items",
        json={
            "title": "Hades",
            "category": "game",
            "status": "to_consume",
            "energy_level": "high",
            "estimated_minutes": 45,
            "tags": ["roguelike", "indie"],
            "area_id": home_id,
        },
    ).json()
    t_new = client.post(
        "/api/v1/leisure/items",
        json={
            "title": "Slow Horses",
            "category": "series",
            "status": "to_consume",
            "creator": "Will Smith",
            "energy_level": "low",
            "estimated_minutes": 50,
            "tags": ["spy", "drama"],
            "notes": "Serie leggera serale",
            "area_id": home_id,
        },
    ).json()
    t_prog = client.post(
        "/api/v1/leisure/items",
        json={
            "title": "Designing Data-Intensive Applications",
            "category": "book",
            "status": "in_progress",
            "creator": "Martin Kleppmann",
            "energy_level": "high",
            "estimated_minutes": 30,
            "progress_note": "Cap. 5",
            "tags": ["tech", "systems"],
            "area_id": studio_id,
        },
    ).json()
    t_done_old = client.post(
        "/api/v1/leisure/items",
        json={"title": "Past Lives", "category": "movie", "status": "completed", "rating": 5},
    ).json()
    t_done_new = client.post(
        "/api/v1/leisure/items",
        json={"title": "The Bear", "category": "series", "status": "completed", "rating": 4},
    ).json()
    t_drop = client.post(
        "/api/v1/leisure/items",
        json={"title": "Corso abbandonato", "category": "course", "status": "dropped", "rating": 2},
    ).json()

    # Make timestamps unambiguous for deterministic ordering checks
    now = datetime.now(UTC)
    db_session.get(LeisureItem, uuid.UUID(t_old["id"])).updated_at = now - timedelta(hours=3)
    db_session.get(LeisureItem, uuid.UUID(t_new["id"])).updated_at = now - timedelta(hours=1)
    db_session.get(LeisureItem, uuid.UUID(t_prog["id"])).updated_at = now - timedelta(hours=5)
    db_session.get(LeisureItem, uuid.UUID(t_done_old["id"])).completed_at = now - timedelta(days=2)
    db_session.get(LeisureItem, uuid.UUID(t_done_new["id"])).completed_at = now - timedelta(days=1)
    db_session.get(LeisureItem, uuid.UUID(t_drop["id"])).completed_at = now - timedelta(hours=2)
    db_session.commit()

    # Active view ordering: in_progress first, then to_consume ordered by updated_at desc
    active_items = client.get("/api/v1/leisure/items?view=active").json()
    assert [x["id"] for x in active_items] == [t_prog["id"], t_new["id"], t_old["id"]]

    # History view ordering: completed_at desc nulls last
    history_items = client.get("/api/v1/leisure/items?view=history").json()
    assert [x["id"] for x in history_items] == [t_drop["id"], t_done_new["id"], t_done_old["id"]]

    # Filters
    def _ids(query: str) -> list[str]:
        return [x["id"] for x in client.get(f"/api/v1/leisure/items?{query}").json()]

    assert _ids("category=game") == [t_old["id"]]
    assert _ids("energy_level=low") == [t_new["id"]]
    assert _ids("max_minutes=35") == [t_prog["id"]]
    assert _ids(f"area_id={studio_id}") == [t_prog["id"]]
    assert _ids("tag=Indie") == [t_old["id"]]
    assert _ids("q=kleppmann") == [t_prog["id"]]
    assert _ids("q=serale") == [t_new["id"]]
    assert _ids("q=roguelike") == [t_old["id"]]

    # Counts endpoint
    counts = client.get("/api/v1/leisure/counts").json()
    assert counts["to_consume"] == 2
    assert counts["in_progress"] == 1
    assert counts["completed"] == 2
    assert counts["dropped"] == 1
    assert counts["active_total"] == 3
    assert counts["history_total"] == 3
    assert set(counts["by_category"].keys()) == {
        "book",
        "movie",
        "series",
        "video",
        "course",
        "podcast",
        "game",
    }
    assert counts["by_category"]["book"] == 1
    assert counts["by_category"]["series"] == 1
    assert counts["by_category"]["game"] == 1
    assert counts["by_category"]["movie"] == 0
    assert counts["by_category"]["course"] == 0
    assert counts["completed_by_category"]["movie"] == 1
    assert counts["completed_by_category"]["series"] == 1
    assert counts["completed_by_category"]["course"] == 0


def test_leisure_promote_to_task_and_unlink_on_task_delete(client):
    areas = client.get("/api/v1/areas").json()
    home_id = areas[0]["id"]
    goal = client.post(
        "/api/v1/goals",
        json={"title": "Cultura personale", "year": 2026, "area_id": home_id},
    ).json()

    item = client.post(
        "/api/v1/leisure/items",
        json={
            "title": "Lex Fridman Podcast #400",
            "category": "podcast",
            "estimated_minutes": 60,
            "notes": "Ascoltare parte 1 su AI",
            "url": "https://example.com/pod400",
            "area_id": home_id,
            "goal_id": goal["id"],
        },
    ).json()

    # Promote with no request body -> inbox task
    promo1 = client.post(f"/api/v1/leisure/items/{item['id']}/promote-task")
    assert promo1.status_code == 201
    p1 = promo1.json()
    assert p1["task"]["title"] == "Lex Fridman Podcast #400"
    assert p1["task"]["status"] == "inbox"
    assert p1["task"]["estimated_minutes"] == 60
    assert p1["task"]["area_id"] == home_id
    assert p1["task"]["goal_id"] == goal["id"]
    assert "Ascoltare parte 1 su AI" in p1["task"]["description"]
    assert "https://example.com/pod400" in p1["task"]["description"]
    assert p1["item"]["linked_task_id"] == p1["task"]["id"]
    assert p1["item"]["linked_task_title"] == "Lex Fridman Podcast #400"

    # Promote with custom title and active status
    promo2 = client.post(
        f"/api/v1/leisure/items/{item['id']}/promote-task",
        json={"status": "active", "title": "Ascoltare podcast stasera"},
    )
    assert promo2.status_code == 201
    p2 = promo2.json()
    assert p2["task"]["title"] == "Ascoltare podcast stasera"
    assert p2["task"]["status"] == "active"
    assert p2["item"]["linked_task_id"] == p2["task"]["id"]
    assert p2["item"]["linked_task_title"] == "Ascoltare podcast stasera"

    # Deleting linked task cleanly unlinks leisure item
    assert client.delete(f"/api/v1/tasks/{p2['task']['id']}").status_code == 204
    refreshed = client.get(f"/api/v1/leisure/items/{item['id']}").json()
    assert refreshed["linked_task_id"] is None
    assert refreshed["linked_task_title"] is None

    # 404 for unknown item
    bad_promo = client.post(f"/api/v1/leisure/items/{uuid.uuid4()}/promote-task", json={})
    assert bad_promo.status_code == 404


def test_leisure_profile_get_and_put(client):
    initial = client.get("/api/v1/leisure/profile")
    assert initial.status_code == 200
    assert initial.json() == {
        "bio_preferences": "",
        "favorite_tags": [],
        "avoid_tags": [],
    }

    updated = client.put(
        "/api/v1/leisure/profile",
        json={
            "bio_preferences": "  Amo sci-fi cerebrale, documentari brevi e giochi indie.  ",
            "favorite_tags": ["  Sci-Fi ", "indie", "sci-fi", ""],
            "avoid_tags": ["Horror", " jump-scares ", "horror"],
        },
    )
    assert updated.status_code == 200
    data = updated.json()
    assert data["bio_preferences"] == "Amo sci-fi cerebrale, documentari brevi e giochi indie."
    assert data["favorite_tags"] == ["sci-fi", "indie"]
    assert data["avoid_tags"] == ["horror", "jump-scares"]

    fetched = client.get("/api/v1/leisure/profile").json()
    assert fetched == data


def test_leisure_ai_context_advisor_sanitization_and_chat(client, db_session, monkeypatch):
    _configure_mock_ai(client)

    # Seed profile & items across statuses
    client.put(
        "/api/v1/leisure/profile",
        json={
            "bio_preferences": "Preferisco thriller psicologici e saggistica tech.",
            "favorite_tags": ["thriller", "tech"],
            "avoid_tags": ["gore"],
        },
    )
    in_prog = client.post(
        "/api/v1/leisure/items",
        json={
            "title": "Severance",
            "category": "series",
            "status": "in_progress",
            "progress_note": "S02E02",
            "energy_level": "medium",
            "estimated_minutes": 45,
            "tags": ["sci-fi", "thriller"],
        },
    ).json()
    backlog = client.post(
        "/api/v1/leisure/items",
        json={
            "title": "Kurzgesagt: Dyson Sphere",
            "category": "video",
            "status": "to_consume",
            "energy_level": "low",
            "estimated_minutes": 15,
            "tags": ["science"],
        },
    ).json()
    client.post(
        "/api/v1/leisure/items",
        json={
            "title": "Ex Machina",
            "category": "movie",
            "status": "completed",
            "rating": 5,
            "notes": "Fantastico",
            "tags": ["sci-fi"],
        },
    )

    # Verify build_leisure_context and build_gtd_context
    l_ctx = build_leisure_context(db_session)
    assert "Preferisco thriller psicologici" in l_ctx
    assert "thriller" in l_ctx
    assert "gore" in l_ctx
    assert f"[leisure_id:{in_prog['id']}]" in l_ctx
    assert "S02E02" in l_ctx
    assert f"[leisure_id:{backlog['id']}]" in l_ctx
    assert "5★" in l_ctx
    assert "Fantastico" in l_ctx

    gtd_ctx = build_gtd_context(db_session)
    assert "## Tempo libero & Interessi" in gtd_ctx
    assert "Severance" in gtd_ctx

    # Ensure Focus Advisor still works properly (not misdetected as leisure advisor)
    fa = client.post("/api/v1/ai/focus-advisor", json={"available_minutes": 30})
    assert fa.status_code == 200
    assert fa.json()["recommendations"][0]["title"] == "Revisiona le priorità di oggi"

    # Leisure Advisor with MockLLMProvider: mix mode
    adv_mix = client.post(
        "/api/v1/ai/leisure-advisor",
        json={
            "available_minutes": 60,
            "energy_level": "low",
            "mode": "mix",
            "categories": ["video", "movie"],
            "mood_note": "Voglio qualcosa di rilassante",
        },
    )
    assert adv_mix.status_code == 200
    mix_data = adv_mix.json()
    assert mix_data["provider"] == "mock"
    assert 2 <= len(mix_data["recommendations"]) <= 3
    sources = {r["source"] for r in mix_data["recommendations"]}
    assert "discovery" in sources
    assert any(
        r["leisure_item_id"] in {in_prog["id"], backlog["id"]}
        for r in mix_data["recommendations"]
    )

    # Leisure Advisor: backlog_only mode
    adv_backlog = client.post(
        "/api/v1/ai/leisure-advisor",
        json={"mode": "backlog_only", "available_minutes": 45},
    )
    assert adv_backlog.status_code == 200
    b_recs = adv_backlog.json()["recommendations"]
    assert len(b_recs) >= 1
    assert all(r["source"] in {"in_progress", "backlog"} for r in b_recs)
    assert all(r["leisure_item_id"] in {in_prog["id"], backlog["id"]} for r in b_recs)

    # Leisure Advisor: discover_only mode
    adv_disc = client.post(
        "/api/v1/ai/leisure-advisor",
        json={"mode": "discover_only"},
    )
    assert adv_disc.status_code == 200
    d_recs = adv_disc.json()["recommendations"]
    assert len(d_recs) >= 2
    assert all(r["source"] == "discovery" and r["leisure_item_id"] is None for r in d_recs)

    # Sanitization test: bogus IDs, invalid categories/sources/energy wrapped in code fence
    class _WeirdMockProvider:
        provider = "mock"
        model = "weird-1"

        async def generate(self, messages: list[ChatMessage], **_kwargs) -> LLMResponse:
            payload = {
                "summary": "Proposte sanificate",
                "recommendations": [
                    {
                        "source": "bad_source",
                        "leisure_item_id": backlog["id"],
                        "title": "Kurzgesagt: Dyson Sphere",
                        "category": "not_a_category",
                        "creator": "Kurzgesagt",
                        "reason": "Breve e stimolante",
                        "suggested_minutes": 15,
                        "energy_level": "ultra_high",
                        "tags": ["  Science ", "science"],
                    },
                    {
                        "source": "backlog",
                        "leisure_item_id": "not-a-valid-uuid",
                        "title": "Titolo scoperto",
                        "category": "podcast",
                        "reason": "Ottimo per stasera",
                        "suggested_minutes": -5,
                        "energy_level": "low",
                        "tags": ["tech"],
                    },
                    {
                        "source": "in_progress",
                        "leisure_item_id": str(uuid.uuid4()),
                        "title": "UUID inesistente",
                        "category": "film",
                        "reason": "Test fallback categoria e ID inesistente",
                    },
                ],
            }
            return LLMResponse(
                content=f"```json\n{json.dumps(payload)}\n```",
                provider=self.provider,
                model=self.model,
            )

    monkeypatch.setattr(
        "app.api.v1.ai.create_llm_provider",
        lambda **_kwargs: _WeirdMockProvider(),
    )

    san = client.post("/api/v1/ai/leisure-advisor")
    assert san.status_code == 200
    s_data = san.json()
    assert s_data["summary"] == "Proposte sanificate"
    assert len(s_data["recommendations"]) == 3
    r0, r1, r2 = s_data["recommendations"]
    assert r0["leisure_item_id"] == backlog["id"]
    assert r0["source"] == "backlog"  # inferred from valid backlog item
    assert r0["category"] == "video"  # inferred from matched item
    assert r0["energy_level"] is None  # invalid energy stripped
    assert r0["tags"] == ["science"]

    assert r1["leisure_item_id"] is None  # invalid UUID sanitized to None
    assert r1["source"] == "discovery"  # unmatched item must be discovery
    assert r1["category"] == "podcast"
    assert r1["suggested_minutes"] is None  # negative minutes sanitized to None
    assert r1["energy_level"] == "low"

    assert r2["leisure_item_id"] is None  # nonexistent DB UUID sanitized to None
    assert r2["source"] == "discovery"
    assert r2["category"] == "movie"  # alias "film" normalized to "movie"

    # Mode + completed item + category enforcement + prose-wrapped JSON extraction
    completed_item = client.post(
        "/api/v1/leisure/items",
        json={"title": "Already Done", "category": "book", "status": "completed", "rating": 5},
    ).json()

    class _EdgeCaseProvider:
        provider = "mock"
        model = "edge-1"

        async def generate(self, messages: list[ChatMessage], **_kwargs) -> LLMResponse:
            payload = {
                "summary": "Edge test",
                "recommendations": [
                    {
                        "source": "discovery",
                        "leisure_item_id": completed_item["id"],
                        "title": "Already Done",
                        "category": "book",
                        "reason": "Completed item should not match active items",
                    },
                    {
                        "source": "discovery",
                        "leisure_item_id": backlog["id"],
                        "title": "Kurzgesagt: Dyson Sphere",
                        "category": "movie",  # wrong category vs DB ("video")
                        "reason": "Should use DB category video and source backlog",
                    },
                    {
                        "source": "discovery",
                        "leisure_item_id": None,
                        "title": "Some Podcast",
                        "category": "podcast",
                        "reason": "Should be filtered out when categories=['video']",
                    },
                ],
            }
            return LLMResponse(
                content=f"Ecco la risposta in JSON:\n{json.dumps(payload)}\nBuona serata!",
                provider=self.provider,
                model=self.model,
            )

    monkeypatch.setattr(
        "app.api.v1.ai.create_llm_provider",
        lambda **_kwargs: _EdgeCaseProvider(),
    )

    # backlog_only + categories=['video'] keeps only active backlog video (with DB category)
    strict_res = client.post(
        "/api/v1/ai/leisure-advisor",
        json={"mode": "backlog_only", "categories": ["video"]},
    )
    assert strict_res.status_code == 200
    strict_recs = strict_res.json()["recommendations"]
    assert len(strict_recs) == 1
    assert strict_recs[0]["leisure_item_id"] == backlog["id"]
    assert strict_recs[0]["source"] == "backlog"
    assert strict_recs[0]["category"] == "video"

    # discover_only ignores valid DB IDs and filters by category
    disc_strict = client.post(
        "/api/v1/ai/leisure-advisor",
        json={"mode": "discover_only", "categories": ["podcast"]},
    )
    assert disc_strict.status_code == 200
    disc_recs = disc_strict.json()["recommendations"]
    assert len(disc_recs) == 1
    assert disc_recs[0]["leisure_item_id"] is None
    assert disc_recs[0]["source"] == "discovery"
    assert disc_recs[0]["category"] == "podcast"

    # Context helpers: categories filter & include_leisure=False
    ctx_video_only = build_leisure_context(db_session, categories=[LeisureCategory.VIDEO])
    assert "Kurzgesagt: Dyson Sphere" in ctx_video_only
    assert "Dune" not in ctx_video_only

    gtd_without_leisure = build_gtd_context(db_session, include_leisure=False)
    assert "## Tempo libero & Interessi" not in gtd_without_leisure

    # Non-JSON fallback test
    class _PlainTextProvider:
        provider = "mock"
        model = "plain-1"

        async def generate(self, messages: list[ChatMessage], **_kwargs) -> LLMResponse:
            return LLMResponse(
                content="Ti consiglio di guardare Severance stasera.",
                provider=self.provider,
                model=self.model,
            )

    monkeypatch.setattr(
        "app.api.v1.ai.create_llm_provider",
        lambda **_kwargs: _PlainTextProvider(),
    )
    plain = client.post("/api/v1/ai/leisure-advisor", json={})
    assert plain.status_code == 200
    assert plain.json()["summary"] == "Ti consiglio di guardare Severance stasera."
    assert plain.json()["recommendations"] == []

    # AI Chat includes leisure context seamlessly
    chat = client.post("/api/v1/ai/chat", json={"message": "Cosa posso fare stasera?"})
    assert chat.status_code == 200
    assert chat.json()["assistant_message"]["role"] == "assistant"


def test_leisure_security_and_validation_edge_cases(client, db_session):
    # Reject javascript:/data: URLs
    bad_url = client.post(
        "/api/v1/leisure/items",
        json={"title": "Bad Link", "category": "video", "url": "javascript:alert(1)"},
    )
    assert bad_url.status_code == 422

    # Reject non-list tags (must not split string into chars)
    bad_tags = client.post(
        "/api/v1/leisure/items",
        json={"title": "Bad Tags", "category": "book", "tags": "sci-fi"},
    )
    assert bad_tags.status_code == 422

    bad_profile_tags = client.put(
        "/api/v1/leisure/profile",
        json={"bio_preferences": "ok", "favorite_tags": "sci-fi", "avoid_tags": []},
    )
    assert bad_profile_tags.status_code == 422

    # Deleting a linked Goal sets goal_id to None (SET NULL)
    plan = client.get("/api/v1/annual-plans/2026").json()
    goal = client.post(
        "/api/v1/goals",
        json={"annual_plan_id": plan["id"], "title": "Read 12 books"},
    ).json()
    item = client.post(
        "/api/v1/leisure/items",
        json={"title": "Hyperion", "category": "book", "goal_id": goal["id"]},
    ).json()
    assert item["goal_id"] == goal["id"]

    assert client.delete(f"/api/v1/goals/{goal['id']}").status_code == 204
    refreshed = client.get(f"/api/v1/leisure/items/{item['id']}").json()
    assert refreshed["goal_id"] is None
    assert refreshed["goal_title"] is None


def test_leisure_paused_status_lifecycle_counts_and_ai(client, db_session):
    _configure_mock_ai(client)

    # Start item in_progress -> pause preserves started_at and keeps completed_at None
    created = client.post(
        "/api/v1/leisure/items",
        json={
            "title": "The Silmarillion",
            "category": "book",
            "status": "in_progress",
            "progress_note": "Capitolo 8",
        },
    ).json()
    assert created["started_at"] is not None
    original_started_at = created["started_at"]

    paused = client.patch(
        f"/api/v1/leisure/items/{created['id']}",
        json={"status": "paused"},
    ).json()
    assert paused["status"] == "paused"
    assert paused["started_at"] == original_started_at
    assert paused["completed_at"] is None

    # Appears in active view (not history) and ordered between in_progress and to_consume
    in_prog = client.post(
        "/api/v1/leisure/items",
        json={"title": "Active Show", "category": "series", "status": "in_progress"},
    ).json()
    todo = client.post(
        "/api/v1/leisure/items",
        json={"title": "Next Movie", "category": "movie", "status": "to_consume"},
    ).json()

    active_list = client.get("/api/v1/leisure/items?view=active").json()
    assert [i["id"] for i in active_list] == [in_prog["id"], paused["id"], todo["id"]]

    history_list = client.get("/api/v1/leisure/items?view=history").json()
    assert all(i["id"] != paused["id"] for i in history_list)

    # Counts include paused in paused & active_total & by_category
    counts = client.get("/api/v1/leisure/counts").json()
    assert counts["paused"] == 1
    assert counts["active_total"] == 3
    assert counts["by_category"]["book"] == 1

    # AI context includes "### In Pausa" and advisor returns source="paused"
    ctx = build_leisure_context(db_session)
    assert "### In Pausa (1)" in ctx
    assert "The Silmarillion" in ctx

    adv = client.post(
        "/api/v1/ai/leisure-advisor",
        json={"mode": "backlog_only", "categories": ["book"]},
    )
    assert adv.status_code == 200
    recs = adv.json()["recommendations"]
    assert len(recs) == 1
    assert recs[0]["leisure_item_id"] == paused["id"]
    assert recs[0]["source"] == "paused"

    # Resuming from paused -> in_progress keeps original started_at
    resumed = client.patch(
        f"/api/v1/leisure/items/{paused['id']}",
        json={"status": "in_progress"},
    ).json()
    assert resumed["status"] == "in_progress"
    assert resumed["started_at"] == original_started_at
    assert resumed["completed_at"] is None
