from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

import httpx
import pytest
from alembic.config import Config
from sqlalchemy import create_engine, inspect

from alembic import command
from app.core.config import settings
from app.core.crypto import (
    decrypt_secret,
    encrypt_secret,
    mask_secret,
    sign_oauth_state,
    verify_oauth_state,
)
from app.providers.base import AIProviderError, ChatMessage
from app.providers.factory import create_llm_provider
from app.services.calendar import EventInterval, compute_free_slots


def test_crypto_helpers_and_oauth_state():
    secret = "sk-proj-1234567890abcdef"
    enc = encrypt_secret(secret)
    assert enc != secret
    assert decrypt_secret(enc) == secret
    assert mask_secret(secret) == "sk-...cdef"
    assert mask_secret("1234") == "****"

    state = sign_oauth_state("google_calendar")
    assert verify_oauth_state(state) is True
    assert verify_oauth_state("invalid-state") is False


def test_compute_free_slots_edge_cases():
    tz = ZoneInfo("Europe/Rome")
    d1 = date(2026, 12, 3)

    events = [
        # All-day event should be ignored
        EventInterval(
            start_at=datetime(2026, 12, 3, 0, 0, tzinfo=tz),
            end_at=datetime(2026, 12, 4, 0, 0, tzinfo=tz),
            is_all_day=True,
        ),
        # Cancelled event should be ignored
        EventInterval(
            start_at=datetime(2026, 12, 3, 9, 0, tzinfo=tz),
            end_at=datetime(2026, 12, 3, 10, 0, tzinfo=tz),
            status="cancelled",
        ),
        # Overlapping busy events: 09:00-10:30 and 10:00-11:00 -> merged 09:00-11:00
        EventInterval(
            start_at=datetime(2026, 12, 3, 9, 0, tzinfo=tz),
            end_at=datetime(2026, 12, 3, 10, 30, tzinfo=tz),
        ),
        EventInterval(
            start_at=datetime(2026, 12, 3, 10, 0, tzinfo=tz),
            end_at=datetime(2026, 12, 3, 11, 0, tzinfo=tz),
        ),
        # Small 10m gap between 11:00 and 11:10 -> ignored (< 15m)
        EventInterval(
            start_at=datetime(2026, 12, 3, 11, 10, tzinfo=tz),
            end_at=datetime(2026, 12, 3, 18, 0, tzinfo=tz),
        ),
    ]

    slots = compute_free_slots(
        events, d1, d1, tz_name="Europe/Rome", work_start_hour=8, work_end_hour=20
    )
    assert len(slots) == 2
    assert slots[0].start_at.hour == 8 and slots[0].end_at.hour == 9
    assert slots[0].duration_minutes == 60
    assert slots[1].start_at.hour == 18 and slots[1].end_at.hour == 20
    assert slots[1].duration_minutes == 120


@pytest.mark.anyio
async def test_llm_providers_with_mock_transport():
    # OpenAI / OpenRouter
    def openai_handler(request: httpx.Request) -> httpx.Response:
        if request.url.path.endswith("/models"):
            return httpx.Response(200, json={"data": [{"id": "gpt-4o-mini"}]})
        return httpx.Response(
            200,
            json={"choices": [{"message": {"content": "Risposta OpenAI"}}]},
        )

    oa_client = httpx.AsyncClient(transport=httpx.MockTransport(openai_handler))
    oa = create_llm_provider(
        provider="openrouter",
        model="google/gemini-2.5-flash",
        api_key="or-key-123",
        client=oa_client,
    )
    ok, _ = await oa.healthcheck()
    assert ok is True
    resp = await oa.generate([ChatMessage(role="user", content="Ciao")], json_mode=True)
    assert resp.content == "Risposta OpenAI"
    await oa_client.aclose()

    # Gemini
    def gemini_handler(request: httpx.Request) -> httpx.Response:
        if "generateContent" in request.url.path:
            return httpx.Response(
                200,
                json={"candidates": [{"content": {"parts": [{"text": "Risposta Gemini"}]}}]},
            )
        return httpx.Response(200, json={"name": "models/gemini-2.5-flash"})

    gem_client = httpx.AsyncClient(transport=httpx.MockTransport(gemini_handler))
    gem = create_llm_provider(
        provider="gemini", model="gemini-2.5-flash", api_key="gem-key", client=gem_client
    )
    ok_g, _ = await gem.healthcheck()
    assert ok_g is True
    resp_g = await gem.generate(
        [ChatMessage(role="system", content="Sys"), ChatMessage(role="user", content="Hi")]
    )
    assert resp_g.content == "Risposta Gemini"
    await gem_client.aclose()

    # Anthropic
    def anthropic_handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"content": [{"type": "text", "text": "Risposta Claude"}]})

    ant_client = httpx.AsyncClient(transport=httpx.MockTransport(anthropic_handler))
    ant = create_llm_provider(
        provider="anthropic",
        model="claude-sonnet-4-20250514",
        api_key="ant-key",
        client=ant_client,
    )
    ok_a, _ = await ant.healthcheck()
    assert ok_a is True
    resp_a = await ant.generate([ChatMessage(role="user", content="Hi")])
    assert resp_a.content == "Risposta Claude"
    await ant_client.aclose()

    # Missing API key error
    bad_oa = create_llm_provider(provider="openai", model="gpt-4o-mini", api_key="")
    with pytest.raises(AIProviderError):
        await bad_oa.generate([ChatMessage(role="user", content="Hi")])


def test_calendar_oauth_sync_events_and_disconnect(client, monkeypatch):
    # Unconfigured state
    monkeypatch.setattr(settings, "google_client_id", "")
    monkeypatch.setattr(settings, "google_client_secret", "")
    assert client.get("/api/v1/calendar/status").json()["configured"] is False
    assert client.get("/api/v1/calendar/oauth/start").status_code == 400
    assert client.get("/api/v1/calendar/events").json()["connected"] is False

    # Configured state
    monkeypatch.setattr(settings, "google_client_id", "test-client-id")
    monkeypatch.setattr(settings, "google_client_secret", "test-client-secret")

    start_res = client.get("/api/v1/calendar/oauth/start")
    assert start_res.status_code == 200
    auth_url = start_res.json()["auth_url"]
    assert "accounts.google.com" in auth_url
    state = auth_url.split("state=")[1].split("&")[0]
    from urllib.parse import unquote

    state = unquote(state)

    # Invalid state redirects with error
    bad_cb = client.get(
        "/api/v1/calendar/oauth/callback?code=abc&state=tampered", follow_redirects=False
    )
    assert bad_cb.status_code == 307
    assert "calendar=error" in bad_cb.headers["location"]

    # Mock Google HTTP calls for callback & sync
    tz = ZoneInfo("Europe/Rome")
    today_rome = datetime.now(tz).date()
    ev_start = datetime(today_rome.year, today_rome.month, today_rome.day, 14, 0, tzinfo=tz)
    ev_end = ev_start + timedelta(hours=1)

    def google_handler(request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        if "oauth2.googleapis.com/token" in url:
            return httpx.Response(
                200,
                json={"access_token": "acc-1", "refresh_token": "ref-1", "expires_in": 3600},
            )
        if "userinfo" in url:
            return httpx.Response(200, json={"email": "user@example.com"})
        if "calendarList" in url:
            return httpx.Response(
                200,
                json={"items": [{"id": "primary", "summary": "Personale", "primary": True}]},
            )
        if "/events" in url:
            return httpx.Response(
                200,
                json={
                    "items": [
                        {
                            "id": "ev-1",
                            "summary": "Standup Team",
                            "start": {"dateTime": ev_start.isoformat()},
                            "end": {"dateTime": ev_end.isoformat()},
                            "status": "confirmed",
                        }
                    ]
                },
            )
        return httpx.Response(404)

    orig_async_client = httpx.AsyncClient

    def _mock_async_client(*_args, **_kwargs):
        return orig_async_client(transport=httpx.MockTransport(google_handler))

    monkeypatch.setattr("app.services.calendar.httpx.AsyncClient", _mock_async_client)

    cb = client.get(
        f"/api/v1/calendar/oauth/callback?code=auth-code&state={state}",
        follow_redirects=False,
    )
    assert cb.status_code == 307
    assert "calendar=connected" in cb.headers["location"]

    status_out = client.get("/api/v1/calendar/status").json()
    assert status_out["connected"] is True
    assert status_out["email"] == "user@example.com"

    today_str = datetime.now(ZoneInfo("Europe/Rome")).date().isoformat()
    events_out = client.get(
        f"/api/v1/calendar/events?start_date={today_str}&end_date={today_str}"
    ).json()
    assert events_out["connected"] is True
    assert len(events_out["events"]) == 1
    assert events_out["events"][0]["title"] == "Standup Team"

    sync_res = client.post("/api/v1/calendar/sync")
    assert sync_res.status_code == 200
    assert sync_res.json()["synced_events"] == 1

    del_res = client.delete("/api/v1/calendar/disconnect")
    assert del_res.status_code == 204
    assert client.get("/api/v1/calendar/status").json()["connected"] is False


def test_settings_ai_masking_preserve_key_and_ai_endpoints(client):
    # Save mock provider with API key
    put1 = client.put(
        "/api/v1/settings/ai",
        json={
            "provider": "mock",
            "model": "mock-1",
            "api_key": "secret-key-9876",
            "temperature": 0.2,
        },
    )
    assert put1.status_code == 200
    s1 = put1.json()
    assert s1["has_api_key"] is True
    assert s1["api_key_masked"] == "sec...9876"
    assert "secret-key-9876" not in str(s1)

    # Update temperature without sending api_key -> preserves existing key
    put2 = client.put(
        "/api/v1/settings/ai",
        json={"provider": "mock", "model": "mock-1", "temperature": 0.4},
    )
    assert put2.status_code == 200
    assert put2.json()["has_api_key"] is True
    assert put2.json()["api_key_masked"] == "sec...9876"

    # Test connection
    test_res = client.post("/api/v1/settings/ai/test", json={"provider": "mock", "model": "mock-1"})
    assert test_res.status_code == 200
    assert test_res.json()["ok"] is True

    # Create a task postponed twice + weekly review
    today = datetime.now(ZoneInfo("Europe/Rome")).date()
    t = client.post(
        "/api/v1/tasks",
        json={"title": "Preparare presentazione", "due_date": today.isoformat(), "priority": 1},
    ).json()
    client.patch(
        f"/api/v1/tasks/{t['id']}",
        json={"due_date": (today + timedelta(days=1)).isoformat()},
    )
    client.patch(
        f"/api/v1/tasks/{t['id']}",
        json={"due_date": (today + timedelta(days=2)).isoformat()},
    )

    review = client.post("/api/v1/weekly-reviews/current").json()

    # Focus Advisor
    fa = client.post(
        "/api/v1/ai/focus-advisor",
        json={"available_minutes": 30, "energy_level": "high"},
    )
    assert fa.status_code == 200
    fa_data = fa.json()
    assert fa_data["provider"] == "mock"
    assert len(fa_data["recommendations"]) >= 1

    # Weekly Review Copilot
    cop = client.post(
        "/api/v1/ai/weekly-review-copilot",
        json={"review_id": review["id"]},
    )
    assert cop.status_code == 200
    cop_data = cop.json()
    assert len(cop_data["chronic_postponed_tasks"]) == 1
    assert cop_data["chronic_postponed_tasks"][0]["postpone_count"] == 2
    assert len(cop_data["suggested_weekly_goals"]) >= 1

    # Verify ai_summary persisted on weekly review
    rev_after = client.get(f"/api/v1/weekly-reviews/{review['id']}").json()
    assert rev_after["ai_summary"] == cop_data["summary"]

    # AI Chat + History + Clear
    chat_res = client.post("/api/v1/ai/chat", json={"message": "Cosa faccio ora?"})
    assert chat_res.status_code == 200
    assert chat_res.json()["assistant_message"]["role"] == "assistant"

    hist = client.get("/api/v1/ai/chat/history").json()
    assert len(hist) == 2

    clr = client.delete("/api/v1/ai/chat/history")
    assert clr.status_code == 204
    assert client.get("/api/v1/ai/chat/history").json() == []

    # Clear API key
    put3 = client.put(
        "/api/v1/settings/ai",
        json={"provider": "mock", "model": "mock-1", "clear_api_key": True},
    )
    assert put3.status_code == 200
    assert put3.json()["has_api_key"] is False


def test_alembic_upgrade_head_includes_m1_3_tables(tmp_path):
    db_file = tmp_path / "alembic_m1_3.db"
    db_url = f"sqlite:///{db_file}"

    cfg = Config("alembic.ini")
    cfg.set_main_option("sqlalchemy.url", db_url)
    command.upgrade(cfg, "head")

    engine = create_engine(db_url)
    tables = set(inspect(engine).get_table_names())
    assert {
        "calendar_connections",
        "calendar_events_cache",
        "app_settings",
        "ai_messages",
    }.issubset(tables)
    engine.dispose()


def test_weekly_review_copilot_bounds_and_previous_goals(client, db_session, monkeypatch):
    from datetime import UTC

    from app.models.task import Task, TaskStatus
    from app.models.weekly_review import WeeklyReview, default_checklist_state
    from app.providers.base import LLMResponse

    prev_review = WeeklyReview(
        week_start_date=date(2026, 3, 2),
        status="completed",
        checklist_state=default_checklist_state(),
        weekly_goals=[
            {
                "id": "pg1",
                "text": "Chiudere bilancio",
                "completed": False,
                "notes": "Rimandato per attesa commercialista",
            },
            {"id": "pg2", "text": "Aggiornare roadmap", "completed": True},
        ],
    )
    target_review = WeeklyReview(
        week_start_date=date(2026, 3, 9),
        status="in_progress",
        checklist_state=default_checklist_state(),
        weekly_goals=[],
    )
    db_session.add_all([prev_review, target_review])
    db_session.add_all(
        [
            Task(
                title="Task nella settimana",
                status=TaskStatus.DONE.value,
                completed_at=datetime(2026, 3, 11, 10, 0, tzinfo=UTC),
            ),
            Task(
                title="Task settimana successiva",
                status=TaskStatus.DONE.value,
                completed_at=datetime(2026, 3, 16, 0, 0, tzinfo=UTC),
            ),
        ]
    )
    db_session.commit()

    captured: dict[str, str] = {}

    class FakeLLM:
        async def generate(self, messages, temperature=0.3, json_mode=False):
            captured["user_prompt"] = messages[-1].content
            payload = (
                '{"summary": "Ok", "went_well_draft": "Bene", '
                '"stop_doing_draft": "Nulla", "start_doing_draft": "Test", '
                '"suggested_weekly_goals": ["Goal 1"]}'
            )
            return LLMResponse(content=payload, provider="mock", model="mock-1")

    monkeypatch.setattr(
        "app.api.v1.ai._build_provider",
        lambda _db: (FakeLLM(), {"temperature": 0.3}),
    )

    res = client.post(
        "/api/v1/ai/weekly-review-copilot",
        json={"review_id": str(target_review.id)},
    )
    assert res.status_code == 200
    prompt = captured["user_prompt"]
    assert "Task nella settimana" in prompt
    assert "Task settimana successiva" not in prompt
    assert "[ ] Chiudere bilancio (Nota: Rimandato per attesa commercialista)" in prompt
    assert "[x] Aggiornare roadmap" in prompt


def test_build_gtd_context_includes_weekly_goal_notes(db_session):
    from app.models.weekly_review import WeeklyReview, default_checklist_state
    from app.services.ai_context import build_gtd_context

    review = WeeklyReview(
        week_start_date=date(2026, 3, 9),
        status="in_progress",
        checklist_state=default_checklist_state(),
        weekly_goals=[
            {
                "id": "g1",
                "text": "Preparare demo",
                "completed": False,
                "notes": "Bloccato su staging",
            },
            {"id": "g2", "text": "Inviare report", "completed": True},
        ],
    )
    db_session.add(review)
    db_session.commit()

    ctx = build_gtd_context(db_session, include_leisure=False)
    assert "[ ] Preparare demo (Nota: Bloccato su staging)" in ctx
    assert "[x] Inviare report" in ctx
    assert "Inviare report (Nota:" not in ctx
