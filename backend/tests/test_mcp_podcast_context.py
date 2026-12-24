import json
import sys
import types
from datetime import UTC, datetime, timedelta

from app.mcp.server import MCP_INSTRUCTIONS
from app.models.leisure import LeisureCategory, LeisureItem, LeisureSource, LeisureStatus
from app.services.ai_context import build_leisure_context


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


def _create_pat(client, name: str = "Podcast MCP Client", scope: str = "read write") -> str:
    res = client.post("/api/v1/mcp/tokens", json={"name": name, "scope": scope})
    assert res.status_code == 201
    return res.json()["token"]


def _seed_podcast_library(db_session):
    """Seed 60 unrated synced podcasts across 3 shows + 2 rated synced + 1 manual + 5 books."""
    now = datetime.now(UTC)

    # 5 older completed books (must NEVER be crowded out by synced podcasts)
    books = []
    for i in range(5):
        ts = now - timedelta(days=90 + i)
        book = LeisureItem(
            title=f"Classic Book {i + 1}",
            category=LeisureCategory.BOOK.value,
            status=LeisureStatus.COMPLETED.value,
            creator=f"Author {i + 1}",
            source=LeisureSource.MANUAL.value,
            rating=5 if i == 0 else None,
            tags=["reading", "classic"],
            completed_at=ts,
            created_at=ts,
            updated_at=ts,
        )
        db_session.add(book)
        books.append(book)

    # 60 unrated auto-synced completed podcast episodes across 3 shows
    # Show A: Pulp Podcast (25 eps, apple_podcasts + spotify, most recent)
    # Show B: The Daily (20 eps, apple_podcasts)
    # Show C: Lex Fridman Podcast (15 eps, spotify)
    show_specs = [
        (
            "Pulp Podcast",
            "Fedez & Mr. Marra",
            25,
            ["interviews", "tech", "culture", "news", "comedy", "extra"],
        ),
        ("The Daily", "The New York Times", 20, ["news", "politics"]),
        ("Lex Fridman Podcast", "Lex Fridman", 15, ["ai", "science"]),
    ]

    ep_idx = 0
    for show_idx, (show_title, creator, count, show_tags) in enumerate(show_specs):
        for j in range(count):
            ep_idx += 1
            # Make Pulp Podcast newest overall, then The Daily, then Lex
            hours_ago = 2 + show_idx * 30 + j
            ts = now - timedelta(hours=hours_ago)
            src = (
                LeisureSource.APPLE_PODCASTS.value
                if (show_idx == 1 or (show_idx == 0 and j % 2 == 0))
                else LeisureSource.SPOTIFY.value
            )
            # Tag frequency: earlier tags appear more often
            ep_tags = show_tags[:3] if j % 2 == 0 else show_tags
            long_desc = (
                f"Provider description for {show_title} episode {j + 1}: "
                + ("dettagli interessanti " * 15)
            )
            ep = LeisureItem(
                title=f"{show_title} Ep {j + 1:02d}",
                category=LeisureCategory.PODCAST.value,
                status=LeisureStatus.COMPLETED.value,
                show_title=show_title,
                creator=creator,
                source=src,
                external_id=f"{src}-ep-{ep_idx}",
                external_metadata={"provider_description": long_desc},
                tags=ep_tags,
                completed_at=ts,
                created_at=ts,
                updated_at=ts,
            )
            db_session.add(ep)

    # 2 older rated auto-synced podcast episodes on Pulp Podcast (ratings 5 and 4 -> avg 4.5)
    for idx, rating in enumerate((5, 4)):
        ts = now - timedelta(days=70 + idx)
        db_session.add(
            LeisureItem(
                title=f"Rated Synced Episode {idx + 1}",
                category=LeisureCategory.PODCAST.value,
                status=LeisureStatus.COMPLETED.value,
                show_title="Pulp Podcast",
                creator="Fedez & Mr. Marra",
                source=LeisureSource.APPLE_PODCASTS.value,
                external_id=f"apple-rated-{idx + 1}",
                rating=rating,
                notes="Episodio memorabile pieno di spunti.",
                tags=["interviews", "ai"],
                completed_at=ts,
                created_at=ts,
                updated_at=ts,
            )
        )

    # 1 older manual completed podcast episode (unrated, must always be kept)
    ts_manual = now - timedelta(days=80)
    db_session.add(
        LeisureItem(
            title="Manual Completed Episode",
            category=LeisureCategory.PODCAST.value,
            status=LeisureStatus.COMPLETED.value,
            show_title="The Daily",
            creator="The New York Times",
            source=LeisureSource.MANUAL.value,
            tags=["news"],
            completed_at=ts_manual,
            created_at=ts_manual,
            updated_at=ts_manual,
        )
    )

    # 2 in_progress episodes + 1 to_consume + 1 rejected + 1 suggested
    ts_active = now - timedelta(minutes=30)
    db_session.add(
        LeisureItem(
            title="Pulp In Progress Ep",
            category=LeisureCategory.PODCAST.value,
            status=LeisureStatus.IN_PROGRESS.value,
            show_title="Pulp Podcast",
            creator="Fedez & Mr. Marra",
            source=LeisureSource.APPLE_PODCASTS.value,
            external_id="apple-inprog-1",
            started_at=ts_active,
            created_at=ts_active,
            updated_at=ts_active,
        )
    )
    db_session.add(
        LeisureItem(
            title="Lex In Progress Ep",
            category=LeisureCategory.PODCAST.value,
            status=LeisureStatus.IN_PROGRESS.value,
            show_title="Lex Fridman Podcast",
            creator="Lex Fridman",
            source=LeisureSource.SPOTIFY.value,
            external_id="spotify-inprog-1",
            started_at=now - timedelta(hours=1),
            created_at=now - timedelta(hours=1),
            updated_at=now - timedelta(hours=1),
        )
    )
    db_session.add(
        LeisureItem(
            title="Lex Backlog Ep",
            category=LeisureCategory.PODCAST.value,
            status=LeisureStatus.TO_CONSUME.value,
            show_title="Lex Fridman Podcast",
            creator="Lex Fridman",
            source=LeisureSource.MANUAL.value,
        )
    )
    db_session.add(
        LeisureItem(
            title="Rejected Show Ep",
            category=LeisureCategory.PODCAST.value,
            status=LeisureStatus.REJECTED.value,
            show_title="Ignored Podcast",
            creator="Someone",
            source=LeisureSource.MCP.value,
        )
    )
    db_session.add(
        LeisureItem(
            title="Suggested Show Ep",
            category=LeisureCategory.PODCAST.value,
            status=LeisureStatus.SUGGESTED.value,
            show_title="Pending Podcast",
            creator="Someone Else",
            source=LeisureSource.MCP.value,
        )
    )
    db_session.commit()


def test_mcp_instructions_include_podcast_guidance():
    assert "podcast_summary" in MCP_INSTRUCTIONS
    assert "list_leisure_items" in MCP_INSTRUCTIONS
    assert "show_title" in MCP_INSTRUCTIONS


def test_mcp_get_leisure_overview_podcast_summary_and_anti_flooding(client, db_session):
    _seed_podcast_library(db_session)
    token = _create_pat(client)

    # 1. Global overview (category=None)
    overview = _parse_tool_result(
        _mcp_rpc(
            client,
            token,
            "tools/call",
            {"name": "get_leisure_overview", "arguments": {}},
        )
    )
    ps = overview["podcast_summary"]
    assert ps is not None
    assert ps["total_completed_episodes"] == 63
    assert ps["total_in_progress_episodes"] == 2
    assert ps["truncated_completed_episodes"] == 30
    assert len(ps["recent_completed_episodes"]) == 30

    # Verify compact episode payload & notes_snippet <= 180 chars (with provider fallback)
    first_recent = ps["recent_completed_episodes"][0]
    assert set(first_recent.keys()) == {
        "id",
        "show_title",
        "title",
        "creator",
        "source",
        "rating",
        "completed_at",
        "tags",
        "notes_snippet",
    }
    assert first_recent["notes_snippet"] is not None
    assert len(first_recent["notes_snippet"]) <= 180

    # Shows aggregated accurately and exclude rejected/suggested
    shows = ps["shows"]
    assert [s["show_title"] for s in shows] == [
        "Pulp Podcast",
        "Lex Fridman Podcast",
        "The Daily",
    ]
    pulp = shows[0]
    assert pulp["creator"] == "Fedez & Mr. Marra"
    assert pulp["completed_count"] == 27  # 25 unrated + 2 rated
    assert pulp["in_progress_count"] == 1
    assert pulp["to_consume_count"] == 0
    assert pulp["avg_rating"] == 4.5
    assert pulp["sources"] == ["apple_podcasts", "spotify"]
    assert len(pulp["top_tags"]) == 5
    assert pulp["last_played_at"] is not None

    lex = shows[1]
    assert lex["completed_count"] == 15
    assert lex["in_progress_count"] == 1
    assert lex["to_consume_count"] == 1
    assert lex["avg_rating"] is None
    assert lex["sources"] == ["manual", "spotify"]

    daily = shows[2]
    assert daily["completed_count"] == 21  # 20 synced + 1 manual
    assert daily["in_progress_count"] == 0
    assert daily["sources"] == ["apple_podcasts", "manual"]

    # Completed bucket caps unrated synced podcasts at 30, keeps ALL 5 books + 2 rated + 1 manual
    completed = overview["completed"]
    assert len(completed) == 5 + 2 + 1 + 30
    completed_titles = {c["title"] for c in completed}
    for i in range(5):
        assert f"Classic Book {i + 1}" in completed_titles
    assert "Rated Synced Episode 1" in completed_titles
    assert "Rated Synced Episode 2" in completed_titles
    assert "Manual Completed Episode" in completed_titles

    # Completed bucket ordered by completed_at desc
    completed_dates = [c["completed_at"] for c in completed if c["completed_at"] is not None]
    assert completed_dates == sorted(completed_dates, reverse=True)

    # 2. Podcast-filtered overview (category="podcast") -> cap is 50
    pod_overview = _parse_tool_result(
        _mcp_rpc(
            client,
            token,
            "tools/call",
            {"name": "get_leisure_overview", "arguments": {"category": "podcast"}},
            req_id=2,
        )
    )
    pod_ps = pod_overview["podcast_summary"]
    assert pod_ps is not None
    assert pod_ps["total_completed_episodes"] == 63
    assert pod_ps["truncated_completed_episodes"] == 10  # 60 - 50
    assert len(pod_ps["recent_completed_episodes"]) == 50
    assert len(pod_overview["completed"]) == 50 + 2 + 1
    assert all(c["category"] == "podcast" for c in pod_overview["completed"])

    # 3. Book-filtered overview (category="book") -> podcast_summary is None
    book_overview = _parse_tool_result(
        _mcp_rpc(
            client,
            token,
            "tools/call",
            {"name": "get_leisure_overview", "arguments": {"category": "book"}},
            req_id=3,
        )
    )
    assert book_overview["podcast_summary"] is None
    assert len(book_overview["completed"]) == 5


def test_mcp_lazy_spotify_refresh_hook_and_error_swallowing(client, monkeypatch):
    token = _create_pat(client)
    calls: list[str] = []

    fake_spotify = types.ModuleType("app.services.spotify")

    def fake_sync(db):
        calls.append("called")

    fake_spotify.maybe_sync_spotify_if_stale_sync = fake_sync
    monkeypatch.setitem(sys.modules, "app.services.spotify", fake_spotify)

    # Global overview calls hook
    _parse_tool_result(
        _mcp_rpc(client, token, "tools/call", {"name": "get_leisure_overview", "arguments": {}})
    )
    assert len(calls) == 1

    # Podcast overview calls hook
    _parse_tool_result(
        _mcp_rpc(
            client,
            token,
            "tools/call",
            {"name": "get_leisure_overview", "arguments": {"category": "podcast"}},
            req_id=2,
        )
    )
    assert len(calls) == 2

    # Book overview does NOT call hook
    _parse_tool_result(
        _mcp_rpc(
            client,
            token,
            "tools/call",
            {"name": "get_leisure_overview", "arguments": {"category": "book"}},
            req_id=3,
        )
    )
    assert len(calls) == 2

    # Errors in Spotify sync are swallowed gracefully
    def failing_sync(db):
        calls.append("failed")
        raise RuntimeError("Spotify 429 rate limited")

    fake_spotify.maybe_sync_spotify_if_stale_sync = failing_sync
    res = _parse_tool_result(
        _mcp_rpc(
            client,
            token,
            "tools/call",
            {"name": "get_leisure_overview", "arguments": {"category": "podcast"}},
            req_id=4,
        )
    )
    assert len(calls) == 3
    assert res["category_filter"] == "podcast"
    assert res["podcast_summary"] is not None


def test_mcp_list_leisure_items_podcast_filters(client, db_session):
    token = _create_pat(client)
    db_session.add_all(
        [
            LeisureItem(
                title="AI Revolution",
                category=LeisureCategory.PODCAST.value,
                status=LeisureStatus.COMPLETED.value,
                show_title="Pulp Podcast",
                creator="Fedez & Mr. Marra",
                source=LeisureSource.APPLE_PODCASTS.value,
            ),
            LeisureItem(
                title="Deep Learning Talk",
                category=LeisureCategory.PODCAST.value,
                status=LeisureStatus.IN_PROGRESS.value,
                show_title="Lex Fridman Podcast",
                creator="Lex Fridman",
                source=LeisureSource.SPOTIFY.value,
            ),
            LeisureItem(
                title="Legacy Episode",
                category=LeisureCategory.PODCAST.value,
                status=LeisureStatus.COMPLETED.value,
                show_title=None,
                creator="Fallback Creator Show",
                source=LeisureSource.MANUAL.value,
            ),
        ]
    )
    db_session.commit()

    # Filter by show_title (case-insensitive)
    by_show = _parse_tool_result(
        _mcp_rpc(
            client,
            token,
            "tools/call",
            {
                "name": "list_leisure_items",
                "arguments": {"category": "podcast", "show_title": "  pulp   podcast  "},
            },
        )
    )
    assert [i["title"] for i in by_show] == ["AI Revolution"]

    # Filter by show_title falling back to creator when show_title is None
    by_creator_fallback = _parse_tool_result(
        _mcp_rpc(
            client,
            token,
            "tools/call",
            {
                "name": "list_leisure_items",
                "arguments": {"category": "podcast", "show_title": "fallback creator show"},
            },
            req_id=2,
        )
    )
    assert [i["title"] for i in by_creator_fallback] == ["Legacy Episode"]

    # Filter by source
    by_spotify = _parse_tool_result(
        _mcp_rpc(
            client,
            token,
            "tools/call",
            {
                "name": "list_leisure_items",
                "arguments": {"category": "podcast", "source": "spotify"},
            },
            req_id=3,
        )
    )
    assert [i["title"] for i in by_spotify] == ["Deep Learning Talk"]

    # Substring q matches show_title
    by_q = _parse_tool_result(
        _mcp_rpc(
            client,
            token,
            "tools/call",
            {
                "name": "list_leisure_items",
                "arguments": {"category": "podcast", "q": "Fridman"},
            },
            req_id=4,
        )
    )
    assert [i["title"] for i in by_q] == ["Deep Learning Talk"]


def test_mcp_create_update_and_suggest_podcast_source_and_dedup(client, db_session):
    token = _create_pat(client)

    # Seed existing synced episodes from Apple Podcasts and Spotify
    db_session.add_all(
        [
            LeisureItem(
                title="Episodio AI in Italia",
                category=LeisureCategory.PODCAST.value,
                status=LeisureStatus.COMPLETED.value,
                show_title="Pulp Podcast",
                creator="Fedez & Mr. Marra",
                source=LeisureSource.APPLE_PODCASTS.value,
                external_id="apple-1",
            ),
            LeisureItem(
                title="Tech Brief",
                category=LeisureCategory.PODCAST.value,
                status=LeisureStatus.IN_PROGRESS.value,
                show_title="The Daily",
                creator="NYT",
                source=LeisureSource.SPOTIFY.value,
                external_id="spotify-1",
            ),
        ]
    )
    db_session.commit()

    # 1. create_leisure_item sets source='mcp' and show_title
    created = _parse_tool_result(
        _mcp_rpc(
            client,
            token,
            "tools/call",
            {
                "name": "create_leisure_item",
                "arguments": {
                    "title": "Nuovo Episodio MCP",
                    "category": "podcast",
                    "show_title": "Acquired",
                    "creator": "Ben Gilbert & David Rosenthal",
                },
            },
        )
    )
    assert created["created"] is True
    assert created["item"]["source"] == "mcp"
    assert created["item"]["show_title"] == "Acquired"
    item_id = created["item"]["id"]

    # 2. update_leisure_item updates show_title
    updated = _parse_tool_result(
        _mcp_rpc(
            client,
            token,
            "tools/call",
            {
                "name": "update_leisure_item",
                "arguments": {"item_id": item_id, "show_title": "Acquired FM"},
            },
            req_id=2,
        )
    )
    assert updated["show_title"] == "Acquired FM"

    # 3. create_leisure_item detects duplicate against Apple Podcasts synced episode
    dup = _parse_tool_result(
        _mcp_rpc(
            client,
            token,
            "tools/call",
            {
                "name": "create_leisure_item",
                "arguments": {
                    "title": "  episodio ai in italia ",
                    "category": "podcast",
                    "show_title": "pulp podcast",
                },
            },
            req_id=3,
        )
    )
    assert dup["created"] is False
    assert dup["duplicate_detected"] is True
    assert dup["existing_item"]["source"] == "apple_podcasts"

    # 4. Different show_title with same episode title is allowed
    same_title_other_show = _parse_tool_result(
        _mcp_rpc(
            client,
            token,
            "tools/call",
            {
                "name": "create_leisure_item",
                "arguments": {
                    "title": "Tech Brief",
                    "category": "podcast",
                    "show_title": "Hard Fork",
                },
            },
            req_id=4,
        )
    )
    assert same_title_other_show["created"] is True
    assert same_title_other_show["item"]["show_title"] == "Hard Fork"

    # 5. suggest_leisure_items saves source='mcp' + show_title and skips Apple/Spotify duplicates
    suggested = _parse_tool_result(
        _mcp_rpc(
            client,
            token,
            "tools/call",
            {
                "name": "suggest_leisure_items",
                "arguments": {
                    "items": [
                        {
                            "title": "NVIDIA Deep Dive",
                            "category": "podcast",
                            "show_title": "Acquired",
                            "creator": "Ben Gilbert",
                            "notes": "Ottima analisi business & tech.",
                            "tags": ["tech", "business"],
                        },
                        {
                            "title": "Episodio AI in Italia",
                            "category": "podcast",
                            "show_title": "Pulp Podcast",
                        },
                        {
                            "title": "tech brief",
                            "category": "podcast",
                            "show_title": "the daily",
                        },
                    ]
                },
            },
            req_id=5,
        )
    )
    assert suggested["created_count"] == 1
    assert suggested["skipped_count"] == 2
    assert suggested["created"][0]["show_title"] == "Acquired"

    # Verify DB item has source == "mcp"
    db_item = db_session.query(LeisureItem).filter_by(title="NVIDIA Deep Dive").one()
    assert db_item.source == LeisureSource.MCP.value
    assert db_item.show_title == "Acquired"


def test_ai_context_podcast_anti_flooding_and_show_summary(db_session):
    now = datetime.now(UTC)

    # 5 older completed books
    for i in range(5):
        ts = now - timedelta(days=60 + i)
        db_session.add(
            LeisureItem(
                title=f"Important Book {i + 1}",
                category=LeisureCategory.BOOK.value,
                status=LeisureStatus.COMPLETED.value,
                creator=f"Book Author {i + 1}",
                source=LeisureSource.MANUAL.value,
                rating=5 if i < 2 else None,
                completed_at=ts,
                created_at=ts,
                updated_at=ts,
            )
        )

    # 30 newer unrated auto-synced completed podcasts across 2 shows
    for i in range(30):
        ts = now - timedelta(hours=i + 1)
        show = "Pulp Podcast" if i % 2 == 0 else "The Daily"
        src = LeisureSource.APPLE_PODCASTS.value if i % 2 == 0 else LeisureSource.SPOTIFY.value
        db_session.add(
            LeisureItem(
                title=f"Synced Pod Ep {i + 1}",
                category=LeisureCategory.PODCAST.value,
                status=LeisureStatus.COMPLETED.value,
                show_title=show,
                creator=show,
                source=src,
                external_id=f"ctx-{src}-{i + 1}",
                completed_at=ts,
                created_at=ts,
                updated_at=ts,
            )
        )

    # 1 rated synced podcast episode + 1 in-progress podcast episode
    ts_rated = now - timedelta(days=20)
    db_session.add(
        LeisureItem(
            title="Best Rated Ep",
            category=LeisureCategory.PODCAST.value,
            status=LeisureStatus.COMPLETED.value,
            show_title="Pulp Podcast",
            creator="Fedez & Mr. Marra",
            source=LeisureSource.APPLE_PODCASTS.value,
            external_id="ctx-rated-1",
            rating=5,
            completed_at=ts_rated,
            created_at=ts_rated,
            updated_at=ts_rated,
        )
    )
    db_session.add(
        LeisureItem(
            title="Currently Listening Ep",
            category=LeisureCategory.PODCAST.value,
            status=LeisureStatus.IN_PROGRESS.value,
            show_title="Pulp Podcast",
            creator="Fedez & Mr. Marra",
            source=LeisureSource.APPLE_PODCASTS.value,
            external_id="ctx-inprog-1",
            started_at=now - timedelta(minutes=15),
            created_at=now - timedelta(minutes=15),
            updated_at=now - timedelta(minutes=15),
        )
    )
    db_session.commit()

    # 1. Global build_leisure_context (categories=None)
    ctx_global = build_leisure_context(db_session, max_history=20)
    assert "### Podcast Seguiti & Ascoltati (riepilogo)" in ctx_global
    assert "Pulp Podcast" in ctx_global
    assert "The Daily" in ctx_global
    assert "[Pulp Podcast] Currently Listening Ep" in ctx_global
    assert "- [completato] (podcast) [Pulp Podcast] Best Rated Ep" in ctx_global

    # ALL 5 older books MUST appear in Storico Tempo Libero (not crowded out by 30 synced podcasts!)
    history_section = ctx_global.split("### Storico Tempo Libero")[1].split("\n### ")[0]
    for i in range(5):
        assert f"Important Book {i + 1}" in history_section
    assert "Best Rated Ep" in history_section

    # 2. Podcast-only build_leisure_context
    ctx_pod = build_leisure_context(
        db_session, categories=[LeisureCategory.PODCAST], max_history=10
    )
    assert "### Podcast Seguiti & Ascoltati (riepilogo)" in ctx_pod
    assert "### Storico Tempo Libero (10)" in ctx_pod
    pod_history = ctx_pod.split("### Storico Tempo Libero (10)")[1].split("\n### ")[0]
    assert "- [completato] (podcast) [Pulp Podcast] Synced Pod Ep 1" in pod_history
    assert "Important Book 1" not in pod_history

    # 3. Book-only build_leisure_context -> no podcast summary section
    ctx_book = build_leisure_context(db_session, categories=[LeisureCategory.BOOK])
    assert "### Podcast Seguiti & Ascoltati (riepilogo)" not in ctx_book
    for i in range(5):
        assert f"Important Book {i + 1}" in ctx_book
