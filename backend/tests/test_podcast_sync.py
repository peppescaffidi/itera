import uuid
from datetime import UTC, datetime, timedelta

from alembic.config import Config
from sqlalchemy import create_engine, inspect

from alembic import command
from app.core.config import settings
from app.core.crypto import encrypt_secret
from app.models.leisure import LeisureCategory, LeisureItem, LeisureSource, LeisureStatus
from app.models.media_connection import MediaConnection
from app.services.podcast_sync import (
    NormalizedPodcastEpisode,
    update_podcast_sync_settings,
    upsert_podcast_episodes,
)


def test_alembic_0008_upgrade_and_downgrade(tmp_path):
    db_file = tmp_path / "alembic_0008.db"
    db_url = f"sqlite:///{db_file}"

    cfg = Config("alembic.ini")
    cfg.set_main_option("sqlalchemy.url", db_url)
    command.upgrade(cfg, "head")

    engine = create_engine(db_url)
    inspector = inspect(engine)
    tables = set(inspector.get_table_names())
    assert "media_connections" in tables
    assert "leisure_items" in tables

    leisure_cols = {c["name"] for c in inspector.get_columns("leisure_items")}
    assert {"source", "external_id", "show_title", "external_metadata"}.issubset(leisure_cols)

    leisure_indexes = {idx["name"] for idx in inspector.get_indexes("leisure_items")}
    assert {
        "ix_leisure_items_source",
        "ix_leisure_items_external_id",
        "ix_leisure_items_show_title",
    }.issubset(leisure_indexes)

    uniques = {uc["name"] for uc in inspector.get_unique_constraints("leisure_items")}
    assert "uq_leisure_items_user_source_external_id" in uniques

    mc_cols = {c["name"] for c in inspector.get_columns("media_connections")}
    assert {
        "id",
        "provider",
        "account_id",
        "display_name",
        "email",
        "scopes",
        "encrypted_access_token",
        "encrypted_refresh_token",
        "token_expiry",
        "settings_json",
        "last_synced_at",
        "last_sync_status",
        "last_sync_error",
        "created_at",
        "updated_at",
    }.issubset(mc_cols)
    engine.dispose()

    command.downgrade(cfg, "0007_mcp_auth_tables")
    engine_down = create_engine(db_url)
    insp_down = inspect(engine_down)
    assert "media_connections" not in set(insp_down.get_table_names())
    down_cols = {c["name"] for c in insp_down.get_columns("leisure_items")}
    assert "source" not in down_cols
    assert "external_id" not in down_cols
    assert "show_title" not in down_cols
    assert "external_metadata" not in down_cols
    engine_down.dispose()

    command.upgrade(cfg, "head")
    engine_reup = create_engine(db_url)
    assert "media_connections" in set(inspect(engine_reup).get_table_names())
    engine_reup.dispose()


def test_podcast_ingestion_anti_noise_filters(db_session):
    now = datetime.now(UTC)

    episodes = [
        # Filtered out: too old (> 365 days default)
        NormalizedPodcastEpisode(
            source="apple_podcasts",
            external_id="ep-old",
            show_title="Old Show",
            episode_title="Ancient Episode",
            duration_seconds=3600,
            playhead_seconds=1800,
            last_played_at=now - timedelta(days=400),
        ),
        # Filtered out: below both min_played_seconds (180) and min_played_pct (10%)
        NormalizedPodcastEpisode(
            source="apple_podcasts",
            external_id="ep-noise",
            show_title="Tech Talk",
            episode_title="Accidental Tap",
            duration_seconds=3600,
            playhead_seconds=60,  # 60s < 180s and 2% < 10%
            last_played_at=now - timedelta(hours=2),
        ),
        # Passes via min_played_seconds (200s >= 180s even though 200/3600 = 6% < 10%)
        NormalizedPodcastEpisode(
            source="apple_podcasts",
            external_id="ep-seconds-pass",
            show_title="Tech Talk",
            episode_title="Long Episode Started",
            duration_seconds=3600,
            playhead_seconds=200,
            last_played_at=now - timedelta(hours=1),
        ),
        # Passes via min_played_pct (60/300 = 20% >= 10% even though 60s < 180s)
        NormalizedPodcastEpisode(
            source="apple_podcasts",
            external_id="ep-pct-pass",
            show_title="Daily News",
            episode_title="Quick Brief",
            duration_seconds=300,
            playhead_seconds=60,
            last_played_at=now - timedelta(minutes=30),
        ),
        # Passes because is_completed=True bypasses min_played_seconds & min_played_pct
        NormalizedPodcastEpisode(
            source="apple_podcasts",
            external_id="ep-completed-bypass",
            show_title="Daily News",
            episode_title="Marked Played",
            duration_seconds=1800,
            playhead_seconds=0,
            is_completed=True,
            last_played_at=now - timedelta(minutes=20),
        ),
        # Auto-completed because completion_pct >= 92%
        NormalizedPodcastEpisode(
            source="apple_podcasts",
            external_id="ep-auto-complete",
            show_title="History Hour",
            episode_title="Almost Done",
            duration_seconds=1000,
            playhead_seconds=930,  # 93%
            is_completed=False,
            last_played_at=now - timedelta(minutes=10),
        ),
    ]

    stats = upsert_podcast_episodes(db_session, episodes)
    assert stats.created == 4
    assert stats.updated == 0
    assert stats.skipped == 0
    assert stats.filtered_out == 2

    items = {
        i.external_id: i
        for i in db_session.query(LeisureItem).filter(LeisureItem.category == "podcast").all()
    }
    assert set(items.keys()) == {
        "ep-seconds-pass",
        "ep-pct-pass",
        "ep-completed-bypass",
        "ep-auto-complete",
    }
    assert items["ep-seconds-pass"].status == LeisureStatus.IN_PROGRESS.value
    assert items["ep-seconds-pass"].progress_note == "3/60 min (6%)"
    assert items["ep-pct-pass"].status == LeisureStatus.IN_PROGRESS.value
    assert items["ep-pct-pass"].progress_note == "1/5 min (20%)"
    assert items["ep-completed-bypass"].status == LeisureStatus.COMPLETED.value
    assert items["ep-completed-bypass"].progress_note is None
    assert items["ep-completed-bypass"].completed_at is not None
    assert items["ep-auto-complete"].status == LeisureStatus.COMPLETED.value
    assert items["ep-auto-complete"].progress_note is None

    # Setting lookback_days = 0 allows unlimited history
    update_podcast_sync_settings(db_session, lookback_days=0)
    stats_unlimited = upsert_podcast_episodes(db_session, [episodes[0]])
    assert stats_unlimited.created == 1
    assert stats_unlimited.filtered_out == 0

    # respect_filters=False allows noisy episode through
    stats_no_filter = upsert_podcast_episodes(db_session, [episodes[1]], respect_filters=False)
    assert stats_no_filter.created == 1
    assert stats_no_filter.filtered_out == 0


def test_podcast_ingestion_idempotency_and_cross_provider_dedup(db_session):
    now = datetime.now(UTC)

    ep1 = NormalizedPodcastEpisode(
        source="apple_podcasts",
        external_id="apple-ep-1",
        show_title="Lex Fridman Podcast",
        episode_title="Ep 400: AI Systems",
        creator="Lex Fridman",
        description="Deep dive into AI systems and alignment.",
        url="https://podcasts.apple.com/ep/400",
        duration_seconds=3600,
        playhead_seconds=1200,
        last_played_at=now - timedelta(hours=2),
        genres=["Technology", "AI"],
        artwork_url="https://example.com/art.jpg",
    )

    s1 = upsert_podcast_episodes(db_session, [ep1])
    assert (s1.created, s1.updated, s1.skipped, s1.filtered_out) == (1, 0, 0, 0)

    # Identical re-sync is strictly idempotent (skipped=1)
    s2 = upsert_podcast_episodes(db_session, [ep1])
    assert (s2.created, s2.updated, s2.skipped, s2.filtered_out) == (0, 0, 1, 0)

    # Cross-provider deduplication by normalized (show_title, title)
    ep_spotify_same = NormalizedPodcastEpisode(
        source="spotify",
        external_id="spotify-ep-xyz",
        show_title="  lex   fridman podcast ",
        episode_title="ep 400:  ai systems  ",
        duration_seconds=3600,
        playhead_seconds=2400,
        last_played_at=now - timedelta(hours=1),
        genres=["Science", "ai"],
    )
    s3 = upsert_podcast_episodes(db_session, [ep_spotify_same])
    assert (s3.created, s3.updated, s3.skipped, s3.filtered_out) == (0, 1, 0, 0)

    all_pods = db_session.query(LeisureItem).filter(LeisureItem.category == "podcast").all()
    assert len(all_pods) == 1
    pod = all_pods[0]
    assert pod.progress_note == "40/60 min (67%)"
    assert pod.tags == ["technology", "ai", "science"]
    assert pod.external_metadata["artwork_url"] == "https://example.com/art.jpg"
    assert pod.external_metadata["completion_pct"] == 67

    # Duplicate inside the same batch does not raise IntegrityError
    ep_dup_a = NormalizedPodcastEpisode(
        source="apple_podcasts",
        external_id="apple-ep-dup",
        show_title="Batch Show",
        episode_title="Batch Ep",
        duration_seconds=1200,
        playhead_seconds=300,
        last_played_at=now,
    )
    ep_dup_b = ep_dup_a.model_copy(update={"playhead_seconds": 600})
    s_batch = upsert_podcast_episodes(db_session, [ep_dup_a, ep_dup_b])
    assert s_batch.created == 1
    assert s_batch.updated == 1


def test_podcast_ingestion_preserves_user_data_and_monotonic_status(client, db_session):
    areas = client.get("/api/v1/areas").json()
    studio_id = uuid.UUID(areas[2]["id"])
    goal = client.post(
        "/api/v1/goals",
        json={"title": "Learn AI", "year": 2026, "area_id": str(studio_id)},
    ).json()
    goal_id = uuid.UUID(goal["id"])

    # Create manual podcast item in backlog with user metadata
    manual = LeisureItem(
        title="Ep 10: Distributed Systems",
        show_title="Systems Pod",
        category=LeisureCategory.PODCAST.value,
        status=LeisureStatus.TO_CONSUME.value,
        source=LeisureSource.MANUAL.value,
        rating=5,
        energy_level="high",
        notes="My personal notes about consensus algorithms",
        tags=["distributed", "favorites"],
        area_id=studio_id,
        goal_id=goal_id,
    )
    db_session.add(manual)
    db_session.commit()

    now = datetime.now(UTC)

    # Syncing in_progress promotes to_consume -> in_progress but preserves user fields
    ep_prog = NormalizedPodcastEpisode(
        source="apple_podcasts",
        external_id="sys-ep-10",
        show_title="Systems Pod",
        episode_title="Ep 10: Distributed Systems",
        description="Provider description should NOT overwrite user notes",
        url="https://podcasts.apple.com/sys/10",
        duration_seconds=2400,
        playhead_seconds=1200,
        last_played_at=now - timedelta(hours=3),
        genres=["Engineering", "Distributed"],
    )
    stats1 = upsert_podcast_episodes(db_session, [ep_prog])
    assert stats1.updated == 1

    db_session.refresh(manual)
    assert manual.status == LeisureStatus.IN_PROGRESS.value
    assert manual.progress_note == "20/40 min (50%)"
    assert manual.rating == 5
    assert manual.energy_level == "high"
    assert manual.notes == "My personal notes about consensus algorithms"
    assert manual.tags == ["distributed", "favorites", "engineering"]
    assert manual.area_id == studio_id
    assert manual.goal_id == goal_id
    assert manual.url == "https://podcasts.apple.com/sys/10"
    assert manual.estimated_minutes == 40

    # Syncing completion promotes in_progress -> completed and clears progress_note
    ep_done = ep_prog.model_copy(
        update={"playhead_seconds": 2400, "is_completed": True, "last_played_at": now}
    )
    stats2 = upsert_podcast_episodes(db_session, [ep_done])
    assert stats2.updated == 1
    db_session.refresh(manual)
    assert manual.status == LeisureStatus.COMPLETED.value
    assert manual.progress_note is None
    assert manual.completed_at is not None

    # Syncing partial playhead on already-completed item MUST NEVER downgrade to in_progress
    ep_rewind = ep_prog.model_copy(
        update={
            "playhead_seconds": 600,
            "is_completed": False,
            "last_played_at": now + timedelta(minutes=5),
        }
    )
    upsert_podcast_episodes(db_session, [ep_rewind])
    db_session.refresh(manual)
    assert manual.status == LeisureStatus.COMPLETED.value
    assert manual.progress_note is None

    # Dropped item MUST NEVER be downgraded/resurrected either
    dropped = LeisureItem(
        title="Ep 99: Boring Episode",
        show_title="Systems Pod",
        category=LeisureCategory.PODCAST.value,
        status=LeisureStatus.DROPPED.value,
        source=LeisureSource.APPLE_PODCASTS.value,
        external_id="sys-ep-99",
    )
    db_session.add(dropped)
    db_session.commit()

    ep_dropped_sync = NormalizedPodcastEpisode(
        source="apple_podcasts",
        external_id="sys-ep-99",
        show_title="Systems Pod",
        episode_title="Ep 99: Boring Episode",
        duration_seconds=1800,
        playhead_seconds=900,
        last_played_at=now,
    )
    upsert_podcast_episodes(db_session, [ep_dropped_sync])
    db_session.refresh(dropped)
    assert dropped.status == LeisureStatus.DROPPED.value


def test_apple_webhook_local_auth_and_batch_validation(client):
    now_iso = datetime.now(UTC).isoformat()
    sample_payload = {
        "episodes": [
            {
                "external_id": "apple-guid-1",
                "show_title": "Morning Brew",
                "episode_title": "Markets Today",
                "duration_seconds": 1200,
                "playhead_seconds": 600,
                "last_played_at": now_iso,
                "genres": ["Business"],
            }
        ],
        "client_info": {"hostname": "MacBook-Pro.local"},
    }

    # 1. Unconfigured token -> 401 or 403
    res_unconf = client.post(
        "/api/v1/integrations/podcasts/apple/sync",
        json=sample_payload,
    )
    assert res_unconf.status_code in (401, 403)

    # 2. Rotate token -> returns plaintext, masked, webhook_url
    rot = client.post("/api/v1/integrations/podcasts/apple/token/rotate")
    assert rot.status_code == 200
    rot_data = rot.json()
    token = rot_data["token"]
    assert len(token) >= 20
    assert rot_data["token_masked"] != token
    assert rot_data["webhook_url"].endswith("/api/v1/integrations/podcasts/apple/sync")

    # 3. Missing token -> 401
    assert (
        client.post("/api/v1/integrations/podcasts/apple/sync", json=sample_payload).status_code
        == 401
    )

    # 4. Invalid token -> 401
    assert (
        client.post(
            "/api/v1/integrations/podcasts/apple/sync",
            json=sample_payload,
            headers={"Authorization": "Bearer wrong-token"},
        ).status_code
        == 401
    )

    # 5. Valid Bearer token -> 200
    ok_res = client.post(
        "/api/v1/integrations/podcasts/apple/sync",
        json=sample_payload,
        headers={"Authorization": f"Bearer {token}"},
    )
    assert ok_res.status_code == 200
    ok_data = ok_res.json()
    assert ok_data["accepted"] is True
    assert ok_data["created"] == 1
    assert ok_data["updated"] == 0
    assert ok_data["skipped"] == 0
    assert ok_data["filtered_out"] == 0
    assert ok_data["synced_at"] is not None
    assert ok_data["spotify_sync"] is None

    # 6. Valid X-Webhook-Token header -> 200 (idempotent skipped=1)
    x_res = client.post(
        "/api/v1/integrations/podcasts/apple/sync",
        json=sample_payload,
        headers={"X-Webhook-Token": token},
    )
    assert x_res.status_code == 200
    assert x_res.json()["skipped"] == 1

    # Check status reflects sync state
    st = client.get("/api/v1/integrations/podcasts/status").json()
    assert st["apple_podcasts"]["webhook_configured"] is True
    assert st["apple_podcasts"]["webhook_token_masked"] == rot_data["token_masked"]
    assert st["apple_podcasts"]["last_synced_at"] is not None
    assert st["apple_podcasts"]["last_counts"]["skipped"] == 1
    assert st["apple_podcasts"]["client_hostname"] == "MacBook-Pro.local"

    # 7. Batch size > 500 -> 422
    too_many = {
        "episodes": [
            {
                "external_id": f"ep-{i}",
                "show_title": "Bulk Show",
                "episode_title": f"Ep {i}",
            }
            for i in range(501)
        ]
    }
    bad_batch = client.post(
        "/api/v1/integrations/podcasts/apple/sync",
        json=too_many,
        headers={"Authorization": f"Bearer {token}"},
    )
    assert bad_batch.status_code == 422

    # 8. Disabled toggle -> 200 {accepted: False, reason: "disabled", ...}
    patch_res = client.patch(
        "/api/v1/integrations/podcasts/settings",
        json={"apple_podcasts_enabled": False},
    )
    assert patch_res.status_code == 200
    assert patch_res.json()["apple_podcasts"]["enabled"] is False

    dis_res = client.post(
        "/api/v1/integrations/podcasts/apple/sync",
        json=sample_payload,
        headers={"Authorization": f"Bearer {token}"},
    )
    assert dis_res.status_code == 200
    dis_data = dis_res.json()
    assert dis_data["accepted"] is False
    assert dis_data["reason"] == "disabled"
    assert dis_data["created"] == 0
    assert dis_data["updated"] == 0
    assert dis_data["skipped"] == 0
    assert dis_data["filtered_out"] == 0


def test_podcast_integrations_status_settings_clamping_and_spotify_state(
    client, db_session, monkeypatch
):
    monkeypatch.setattr(settings, "spotify_client_id", "")
    monkeypatch.setattr(settings, "spotify_client_secret", "")

    st0 = client.get("/api/v1/integrations/podcasts/status")
    assert st0.status_code == 200
    d0 = st0.json()
    assert d0["apple_podcasts"]["enabled"] is True
    assert d0["apple_podcasts"]["webhook_configured"] is False
    assert d0["spotify"]["configured"] is False
    assert d0["spotify"]["connected"] is False
    assert d0["spotify"]["music_ready"] is False
    assert d0["filters"] == {
        "lookback_days": 365,
        "min_played_seconds": 180,
        "min_played_pct": 10,
    }

    # Settings clamping upper bounds
    st_high = client.patch(
        "/api/v1/integrations/podcasts/settings",
        json={
            "lookback_days": 99999,
            "min_played_seconds": 99999,
            "min_played_pct": 500,
        },
    ).json()
    assert st_high["filters"] == {
        "lookback_days": 3650,
        "min_played_seconds": 7200,
        "min_played_pct": 100,
    }

    # Settings clamping lower bounds
    st_low = client.patch(
        "/api/v1/integrations/podcasts/settings",
        json={
            "lookback_days": -10,
            "min_played_seconds": -5,
            "min_played_pct": -1,
        },
    ).json()
    assert st_low["filters"] == {
        "lookback_days": 0,
        "min_played_seconds": 0,
        "min_played_pct": 0,
    }

    # Configure Spotify env vars + create MediaConnection row
    monkeypatch.setattr(settings, "spotify_client_id", "sp-client-id")
    monkeypatch.setattr(settings, "spotify_client_secret", "sp-client-secret")

    now = datetime.now(UTC)
    conn = MediaConnection(
        provider="spotify",
        account_id="user123",
        display_name="Giuseppe",
        email="giuseppe@example.com",
        scopes=["user-library-read", "user-read-recently-played", "user-top-read"],
        encrypted_access_token=encrypt_secret("access-tok"),
        encrypted_refresh_token=encrypt_secret("refresh-tok"),
        settings_json={},
        last_synced_at=now,
        last_sync_status="ok",
    )
    db_session.add(conn)
    db_session.commit()

    st_sp = client.get("/api/v1/integrations/podcasts/status").json()
    assert st_sp["spotify"]["configured"] is True
    assert st_sp["spotify"]["connected"] is True
    assert st_sp["spotify"]["display_name"] == "Giuseppe"
    assert st_sp["spotify"]["email"] == "giuseppe@example.com"
    assert st_sp["spotify"]["music_ready"] is True
    assert st_sp["spotify"]["last_sync_status"] == "ok"


def test_leisure_show_title_filters_and_podcast_shows_endpoint(client, db_session):
    now = datetime.now(UTC)

    # Create manual podcast with show_title + blank stripping test
    p1 = client.post(
        "/api/v1/leisure/items",
        json={
            "title": "Episode 1",
            "category": "podcast",
            "status": "to_consume",
            "show_title": "  The Daily  ",
            "creator": "NYT",
        },
    )
    assert p1.status_code == 201
    p1_data = p1.json()
    assert p1_data["show_title"] == "The Daily"
    assert p1_data["source"] == "manual"
    assert p1_data["external_id"] is None

    # Patch show_title and clear to None
    patched = client.patch(
        f"/api/v1/leisure/items/{p1_data['id']}",
        json={"show_title": "   "},
    )
    assert patched.status_code == 200
    assert patched.json()["show_title"] is None

    # Restore show_title
    client.patch(
        f"/api/v1/leisure/items/{p1_data['id']}",
        json={"show_title": "The Daily"},
    )

    # Sync episodes from Apple & Spotify across two shows
    upsert_podcast_episodes(
        db_session,
        [
            NormalizedPodcastEpisode(
                source="apple_podcasts",
                external_id="daily-ep-2",
                show_title="The Daily",
                episode_title="Episode 2",
                creator="NYT",
                duration_seconds=1800,
                playhead_seconds=900,
                last_played_at=now - timedelta(hours=1),
            ),
            NormalizedPodcastEpisode(
                source="spotify",
                external_id="daily-ep-3",
                show_title="the daily",
                episode_title="Episode 3",
                creator="NYT",
                duration_seconds=1800,
                playhead_seconds=1800,
                is_completed=True,
                last_played_at=now - timedelta(minutes=10),
            ),
            NormalizedPodcastEpisode(
                source="apple_podcasts",
                external_id="huberman-1",
                show_title="Huberman Lab",
                episode_title="Sleep Toolkit",
                creator="Andrew Huberman",
                duration_seconds=3600,
                playhead_seconds=3600,
                is_completed=True,
                last_played_at=now - timedelta(days=2),
            ),
        ],
    )

    # Manual podcast without show_title (falls back to creator)
    fallback_pod = client.post(
        "/api/v1/leisure/items",
        json={
            "title": "Solo Episode",
            "category": "podcast",
            "status": "in_progress",
            "creator": "Indie Host",
        },
    ).json()
    db_session.get(LeisureItem, uuid.UUID(fallback_pod["id"])).updated_at = now - timedelta(days=5)
    db_session.get(LeisureItem, uuid.UUID(fallback_pod["id"])).started_at = now - timedelta(days=5)

    # Suggested and rejected podcasts MUST be excluded from podcast-shows
    client.post(
        "/api/v1/leisure/items",
        json={
            "title": "Suggested Ep",
            "category": "podcast",
            "status": "suggested",
            "show_title": "Suggested Show",
        },
    )
    client.post(
        "/api/v1/leisure/items",
        json={
            "title": "Rejected Ep",
            "category": "podcast",
            "status": "rejected",
            "show_title": "Rejected Show",
        },
    )
    # Non-podcast item with show_title ignored
    client.post(
        "/api/v1/leisure/items",
        json={
            "title": "Some Book",
            "category": "book",
            "status": "completed",
            "show_title": "Book Series",
        },
    )
    db_session.commit()

    # Filter GET /items by show_title (case-insensitive exact match after strip)
    by_show = client.get("/api/v1/leisure/items?show_title=%20THE%20DAILY%20").json()
    assert len(by_show) == 3

    # Filter GET /items by source
    by_source = client.get("/api/v1/leisure/items?source=spotify").json()
    assert len(by_source) == 1
    assert by_source[0]["external_id"] == "daily-ep-3"

    # Search q includes show_title
    by_q = client.get("/api/v1/leisure/items?q=huberman").json()
    assert len(by_q) == 1
    assert by_q[0]["show_title"] == "Huberman Lab"

    # GET /podcast-shows?view=all
    shows_all = client.get("/api/v1/leisure/podcast-shows").json()
    assert [s["show_title"].lower() for s in shows_all] == [
        "the daily",
        "huberman lab",
        "indie host",
    ]
    daily = shows_all[0]
    assert daily["to_consume_count"] == 1
    assert daily["in_progress_count"] == 1
    assert daily["completed_count"] == 1
    assert daily["total_count"] == 3
    assert set(daily["sources"]) == {"manual", "apple_podcasts", "spotify"}

    # GET /podcast-shows?view=active
    shows_active = client.get("/api/v1/leisure/podcast-shows?view=active").json()
    assert [s["show_title"].lower() for s in shows_active] == ["the daily", "indie host"]
    assert shows_active[0]["total_count"] == 2
    assert shows_active[0]["completed_count"] == 0

    # GET /podcast-shows?view=history
    shows_history = client.get("/api/v1/leisure/podcast-shows?view=history").json()
    assert [s["show_title"].lower() for s in shows_history] == ["the daily", "huberman lab"]
    assert shows_history[0]["completed_count"] == 1
    assert shows_history[0]["total_count"] == 1


def test_podcast_sync_edge_cases_and_auth_isolation(client, db_session, monkeypatch):
    now = datetime.now(UTC)

    # Episode without duration_seconds uses "X min ascoltati", sanitizes HTML notes & bad URLs
    ep_no_dur = NormalizedPodcastEpisode(
        source="apple_podcasts",
        external_id="no-dur-1",
        show_title="Indie Cast",
        episode_title="Unbounded Talk",
        description="<p>Hello <b>world</b> from   podcast!</p>",
        url="javascript:alert(1)",
        duration_seconds=None,
        playhead_seconds=420,
        last_played_at=now,
    )
    stats = upsert_podcast_episodes(db_session, [ep_no_dur])
    assert stats.created == 1

    item = (
        db_session.query(LeisureItem)
        .filter(LeisureItem.external_id == "no-dur-1")
        .one()
    )
    assert item.progress_note == "7 min ascoltati"
    assert item.notes == "Hello world from podcast!"
    assert item.url is None

    # Spotify connected without music scopes -> music_ready is False
    conn = MediaConnection(
        provider="spotify",
        account_id="u2",
        display_name="Podcast Only",
        scopes=["user-library-read"],
        encrypted_access_token=encrypt_secret("tok"),
        settings_json={},
    )
    db_session.add(conn)
    db_session.commit()

    st = client.get("/api/v1/integrations/podcasts/status").json()
    assert st["spotify"]["connected"] is True
    assert st["spotify"]["music_ready"] is False

    # Rotate webhook token, then enforce bearer auth to confirm public webhook still works
    token = client.post("/api/v1/integrations/podcasts/apple/token/rotate").json()["token"]
    from fastapi import HTTPException, status

    def _reject_unauthenticated(_req, _db):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing or invalid authorization header",
        )

    monkeypatch.setattr("app.core.extensions._auth_provider", _reject_unauthenticated)

    # Authenticated status endpoint rejects missing token
    assert client.get("/api/v1/integrations/podcasts/status").status_code == 401

    # Public webhook succeeds with webhook Bearer token & trigger_spotify_sync=True hook
    res = client.post(
        "/api/v1/integrations/podcasts/apple/sync",
        json={"episodes": [], "trigger_spotify_sync": True},
        headers={"Authorization": f"Bearer {token}"},
    )
    assert res.status_code == 200
    assert res.json()["accepted"] is True
    assert res.json()["spotify_sync"] is None


def test_review_regressions_revision_length_show_fallback_and_metadata(client, db_session):
    from alembic.script import ScriptDirectory

    # 1. Every Alembic revision ID must fit PostgreSQL VARCHAR(32) alembic_version.version_num
    script = ScriptDirectory.from_config(Config("alembic.ini"))
    for rev in script.walk_revisions():
        assert len(rev.revision) <= 32, f"Revision {rev.revision} exceeds 32 chars"

    # 2. Legacy/manual podcast with show_title=None and creator="  Pulp   Podcast  "
    legacy = LeisureItem(
        title="Puntata Storica",
        category=LeisureCategory.PODCAST.value,
        status=LeisureStatus.COMPLETED.value,
        creator="  Pulp   Podcast  ",
        show_title=None,
    )
    db_session.add(legacy)
    db_session.commit()

    shows = client.get("/api/v1/leisure/podcast-shows", params={"view": "history"}).json()
    assert len(shows) == 1
    filtered = client.get(
        "/api/v1/leisure/items",
        params={"category": "podcast", "show_title": "Pulp Podcast"},
    ).json()
    assert [it["title"] for it in filtered] == ["Puntata Storica"]

    # 3. Completed Apple episode with playhead=0 -> completion_pct=100, capped desc, file:// dropped
    long_desc = "A" * 3000
    upsert_podcast_episodes(
        db_session,
        [
            NormalizedPodcastEpisode(
                source="apple_podcasts",
                external_id="apple-completed-zero-playhead",
                show_title="Tintoria",
                episode_title="Ep 200",
                description=long_desc,
                url="file:///etc/passwd",
                duration_seconds=3600,
                playhead_seconds=0,
                is_completed=True,
                last_played_at=datetime.now(UTC),
            )
        ],
    )
    ep = (
        db_session.query(LeisureItem)
        .filter(LeisureItem.external_id == "apple-completed-zero-playhead")
        .one()
    )
    assert ep.url is None
    assert ep.external_metadata["completion_pct"] == 100
    assert len(ep.external_metadata["provider_description"]) <= 1500


