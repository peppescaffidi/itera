from __future__ import annotations

from datetime import UTC, datetime, timedelta
from urllib.parse import parse_qs, unquote, urlparse

import httpx
import pytest

from app.core.config import settings
from app.core.crypto import decrypt_secret, encrypt_secret, sign_oauth_state, sign_user_oauth_state
from app.core.database import get_current_user_id
from app.models.leisure import LeisureCategory, LeisureItem, LeisureStatus
from app.models.media_connection import MediaConnection
from app.services.podcast_sync import NormalizedPodcastEpisode, upsert_podcast_episodes
from app.services.spotify import (
    SPOTIFY_SCOPES,
    SpotifyServiceError,
    ensure_valid_access_token,
    maybe_sync_spotify_if_stale_sync,
    sync_spotify_podcasts,
)


def _configure_spotify(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(settings, "spotify_client_id", "sp-test-client-id")
    monkeypatch.setattr(settings, "spotify_client_secret", "sp-test-client-secret")
    monkeypatch.setattr(
        settings,
        "spotify_redirect_uri",
        "http://127.0.0.1:8000/api/v1/integrations/spotify/oauth/callback",
    )
    monkeypatch.setattr(settings, "frontend_url", "http://localhost:3000")


_REAL_ASYNC_CLIENT = httpx.AsyncClient


def _patch_spotify_http(monkeypatch: pytest.MonkeyPatch, handler) -> None:
    def _mock_async_client(*_args, **_kwargs):
        return _REAL_ASYNC_CLIENT(transport=httpx.MockTransport(handler))

    monkeypatch.setattr("app.services.spotify.httpx.AsyncClient", _mock_async_client)


def test_spotify_oauth_start_unconfigured_and_configured(client, monkeypatch):
    monkeypatch.setattr(settings, "spotify_client_id", "")
    monkeypatch.setattr(settings, "spotify_client_secret", "")

    res_unconf = client.get("/api/v1/integrations/spotify/oauth/start")
    assert res_unconf.status_code == 400

    _configure_spotify(monkeypatch)
    res = client.get("/api/v1/integrations/spotify/oauth/start")
    assert res.status_code == 200
    auth_url = res.json()["auth_url"]
    parsed = urlparse(auth_url)
    assert parsed.scheme == "https"
    assert parsed.netloc == "accounts.spotify.com"
    assert parsed.path == "/authorize"

    qs = parse_qs(parsed.query)
    assert qs["response_type"] == ["code"]
    assert qs["client_id"] == ["sp-test-client-id"]
    assert qs["redirect_uri"] == [
        "http://127.0.0.1:8000/api/v1/integrations/spotify/oauth/callback"
    ]
    assert qs["show_dialog"] == ["false"]
    assert len(qs["state"][0]) > 10

    scopes = set(qs["scope"][0].split())
    assert scopes == set(SPOTIFY_SCOPES)
    assert {
        "user-library-read",
        "user-read-playback-position",
        "user-read-recently-played",
        "user-top-read",
    }.issubset(scopes)


def test_spotify_oauth_callback_errors_and_happy_path(client, db_session, monkeypatch):
    _configure_spotify(monkeypatch)

    # 1. Provider returned error
    err_cb = client.get(
        "/api/v1/integrations/spotify/oauth/callback?error=access_denied",
        follow_redirects=False,
    )
    assert err_cb.status_code == 307
    assert (
        err_cb.headers["location"]
        == "http://localhost:3000/settings?spotify=error&reason=access_denied"
    )

    # 2. Tampered state
    bad_cb = client.get(
        "/api/v1/integrations/spotify/oauth/callback?code=abc&state=tampered",
        follow_redirects=False,
    )
    assert bad_cb.status_code == 307
    assert (
        bad_cb.headers["location"]
        == "http://localhost:3000/settings?spotify=error&reason=invalid_state"
    )

    # 3. Cross-provider state (Google Calendar state must not validate for Spotify)
    google_state = sign_oauth_state("google_calendar")
    cross_cb = client.get(
        f"/api/v1/integrations/spotify/oauth/callback?code=abc&state={google_state}",
        follow_redirects=False,
    )
    assert cross_cb.status_code == 307
    assert "reason=invalid_state" in cross_cb.headers["location"]

    # 4. Happy path: start -> callback -> encrypted tokens + music_ready + redirect
    start_url = client.get("/api/v1/integrations/spotify/oauth/start").json()["auth_url"]
    state = unquote(parse_qs(urlparse(start_url).query)["state"][0])

    def handler(request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        if url == "https://accounts.spotify.com/api/token":
            assert request.headers.get("authorization", "").startswith("Basic ")
            return httpx.Response(
                200,
                json={
                    "access_token": "sp-acc-token-1",
                    "refresh_token": "sp-ref-token-1",
                    "expires_in": 3600,
                    "scope": " ".join(SPOTIFY_SCOPES),
                },
            )
        if url == "https://api.spotify.com/v1/me":
            assert request.headers.get("authorization") == "Bearer sp-acc-token-1"
            return httpx.Response(
                200,
                json={
                    "id": "spotify-user-42",
                    "display_name": "Giuseppe S.",
                    "email": "giuseppe@example.com",
                },
            )
        if "/v1/me/shows" in url:
            return httpx.Response(200, json={"items": [], "next": None})
        if "/v1/me/episodes" in url:
            return httpx.Response(200, json={"items": [], "next": None})
        return httpx.Response(404)

    _patch_spotify_http(monkeypatch, handler)

    cb = client.get(
        f"/api/v1/integrations/spotify/oauth/callback?code=valid-code&state={state}",
        follow_redirects=False,
    )
    assert cb.status_code == 307
    assert cb.headers["location"] == "http://localhost:3000/settings?spotify=connected"

    conn = db_session.query(MediaConnection).filter_by(provider="spotify").one()
    assert conn.account_id == "spotify-user-42"
    assert conn.display_name == "Giuseppe S."
    assert conn.email == "giuseppe@example.com"
    assert conn.encrypted_access_token != "sp-acc-token-1"
    assert decrypt_secret(conn.encrypted_access_token, user_id=conn.user_id) == "sp-acc-token-1"
    assert conn.encrypted_refresh_token is not None
    assert decrypt_secret(conn.encrypted_refresh_token, user_id=conn.user_id) == "sp-ref-token-1"
    assert conn.settings_json == {"sync_podcasts": True, "sync_music": False}
    assert conn.last_sync_status == "ok"
    assert conn.last_synced_at is not None

    status_out = client.get("/api/v1/integrations/podcasts/status").json()
    assert status_out["spotify"]["configured"] is True
    assert status_out["spotify"]["connected"] is True
    assert status_out["spotify"]["display_name"] == "Giuseppe S."
    assert status_out["spotify"]["email"] == "giuseppe@example.com"
    assert status_out["spotify"]["music_ready"] is True
    assert set(status_out["spotify"]["scopes"]) == set(SPOTIFY_SCOPES)


def test_spotify_oauth_callback_succeeds_even_if_initial_sync_fails(
    client, db_session, monkeypatch
):
    _configure_spotify(monkeypatch)
    state = sign_user_oauth_state("spotify", get_current_user_id(db_session))

    def handler(request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        if url == "https://accounts.spotify.com/api/token":
            return httpx.Response(
                200,
                json={
                    "access_token": "sp-acc-2",
                    "refresh_token": "sp-ref-2",
                    "expires_in": 3600,
                    "scope": " ".join(SPOTIFY_SCOPES),
                },
            )
        if url == "https://api.spotify.com/v1/me":
            return httpx.Response(200, json={"id": "u-err", "display_name": "Test User"})
        if "/v1/me/shows" in url:
            return httpx.Response(503, json={"error": {"message": "Service unavailable"}})
        return httpx.Response(404)

    _patch_spotify_http(monkeypatch, handler)

    cb = client.get(
        f"/api/v1/integrations/spotify/oauth/callback?code=c2&state={state}",
        follow_redirects=False,
    )
    assert cb.status_code == 307
    assert cb.headers["location"] == "http://localhost:3000/settings?spotify=connected"

    conn = db_session.query(MediaConnection).filter_by(provider="spotify").one()
    assert conn.account_id == "u-err"
    assert conn.last_sync_status == "error"
    assert conn.last_sync_error is not None


@pytest.mark.anyio
async def test_spotify_token_refresh_persists_rotated_refresh_token(db_session, monkeypatch):
    _configure_spotify(monkeypatch)
    conn = MediaConnection(
        provider="spotify",
        account_id="u-refresh",
        scopes=list(SPOTIFY_SCOPES),
        encrypted_access_token=encrypt_secret("expired-access"),
        encrypted_refresh_token=encrypt_secret("old-refresh"),
        token_expiry=datetime.now(UTC) + timedelta(minutes=2),  # within 5 min buffer
        settings_json={"sync_podcasts": True, "sync_music": False},
    )
    db_session.add(conn)
    db_session.commit()

    def handler(request: httpx.Request) -> httpx.Response:
        assert str(request.url) == "https://accounts.spotify.com/api/token"
        body = request.content.decode("utf-8")
        assert "grant_type=refresh_token" in body
        assert "refresh_token=old-refresh" in body
        return httpx.Response(
            200,
            json={
                "access_token": "fresh-access-token",
                "refresh_token": "rotated-refresh-token",
                "expires_in": 3600,
            },
        )

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as http:
        token = await ensure_valid_access_token(db_session, conn, client=http)

    assert token == "fresh-access-token"
    db_session.refresh(conn)
    assert decrypt_secret(conn.encrypted_access_token, user_id=conn.user_id) == "fresh-access-token"
    assert (
        decrypt_secret(conn.encrypted_refresh_token or "", user_id=conn.user_id)
        == "rotated-refresh-token"
    )
    assert conn.token_expiry is not None
    expiry_utc = (
        conn.token_expiry.replace(tzinfo=UTC)
        if conn.token_expiry.tzinfo is None
        else conn.token_expiry
    )
    assert expiry_utc > datetime.now(UTC) + timedelta(minutes=50)


@pytest.mark.anyio
async def test_spotify_sync_shows_episodes_saved_cutoff_and_cross_provider_dedup(
    db_session, monkeypatch
):
    _configure_spotify(monkeypatch)
    now = datetime.now(UTC)
    recent_date = (now - timedelta(days=5)).date().isoformat()
    very_old_date = (now - timedelta(days=500)).date().isoformat()

    # Pre-existing Apple Podcasts episode to verify cross-provider deduplication
    upsert_podcast_episodes(
        db_session,
        [
            NormalizedPodcastEpisode(
                source="apple_podcasts",
                external_id="apple-ep-100",
                show_title="Tech Deep Dive",
                episode_title="Distributed Systems 101",
                creator="Tech Deep Dive",
                duration_seconds=3600,
                playhead_seconds=600,
                is_completed=False,
                last_played_at=now - timedelta(days=2),
            )
        ],
    )

    conn = MediaConnection(
        provider="spotify",
        account_id="u-sync",
        scopes=list(SPOTIFY_SCOPES),
        encrypted_access_token=encrypt_secret("valid-tok"),
        encrypted_refresh_token=encrypt_secret("ref-tok"),
        token_expiry=now + timedelta(hours=1),
        settings_json={"sync_podcasts": True, "sync_music": False},
    )
    db_session.add(conn)
    db_session.commit()

    requested_urls: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        requested_urls.append(url)
        if "/v1/me/shows" in url:
            return httpx.Response(
                200,
                json={
                    "items": [
                        {
                            "added_at": now.isoformat(),
                            "show": {
                                "id": "show-1",
                                "name": "Tech Deep Dive",
                                "publisher": "Tech Media",
                                "external_urls": {"spotify": "https://open.spotify.com/show/show-1"},
                                "images": [{"url": "https://img.spotify.com/show1.jpg"}],
                            },
                        },
                        {
                            "added_at": now.isoformat(),
                            "show": {
                                "id": "show-old",
                                "name": "Ancient Archive",
                                "publisher": "Old Publisher",
                                "external_urls": {
                                    "spotify": "https://open.spotify.com/show/show-old"
                                },
                                "images": [],
                            },
                        },
                    ],
                    "next": None,
                },
            )
        if "/v1/shows/show-1/episodes" in url:
            return httpx.Response(
                200,
                json={
                    "items": [
                        # 1. Cross-provider match with Apple Podcasts, now fully played on Spotify!
                        {
                            "id": "ep-cross",
                            "name": "Distributed Systems 101",
                            "description": "Deep dive into consensus.",
                            "duration_ms": 3_600_000,
                            "release_date": recent_date,
                            "external_urls": {
                                "spotify": "https://open.spotify.com/episode/ep-cross"
                            },
                            "images": [{"url": "https://img.spotify.com/ep-cross.jpg"}],
                            "resume_point": {"fully_played": True, "resume_position_ms": 0},
                        },
                        # 2. In-progress episode (15 min of 60 min -> 25%)
                        {
                            "id": "ep-inprog",
                            "name": "Event Sourcing Patterns",
                            "description": "CQRS and event logs.",
                            "duration_ms": 3_600_000,
                            "release_date": recent_date,
                            "external_urls": {
                                "spotify": "https://open.spotify.com/episode/ep-inprog"
                            },
                            "images": [],
                            "resume_point": {"fully_played": False, "resume_position_ms": 900_000},
                        },
                        # 3. Unplayed episode -> must be skipped
                        {
                            "id": "ep-unplayed",
                            "name": "Not Started Yet",
                            "description": "Brand new.",
                            "duration_ms": 1_800_000,
                            "release_date": recent_date,
                            "external_urls": {
                                "spotify": "https://open.spotify.com/episode/ep-unplayed"
                            },
                            "resume_point": {"fully_played": False, "resume_position_ms": 0},
                        },
                    ],
                    "next": None,
                },
            )
        if "/v1/shows/show-old/episodes" in url and "page=2" not in url:
            # All episodes older than lookback cutoff (365 + 30) and none played -> must stop!
            return httpx.Response(
                200,
                json={
                    "items": [
                        {
                            "id": "ep-ancient-1",
                            "name": "Ancient Ep 1",
                            "duration_ms": 1_800_000,
                            "release_date": very_old_date,
                            "resume_point": {"fully_played": False, "resume_position_ms": 0},
                        }
                    ],
                    "next": "https://api.spotify.com/v1/shows/show-old/episodes?offset=50&limit=50&page=2",
                },
            )
        if "/v1/me/episodes" in url:
            return httpx.Response(
                200,
                json={
                    "items": [
                        # Duplicate of ep-inprog from followed show -> deduplicated in-memory
                        {
                            "added_at": now.isoformat(),
                            "episode": {
                                "id": "ep-inprog",
                                "name": "Event Sourcing Patterns",
                                "duration_ms": 3_600_000,
                                "release_date": recent_date,
                                "show": {
                                    "id": "show-1",
                                    "name": "Tech Deep Dive",
                                    "publisher": "Tech Media",
                                },
                                "resume_point": {
                                    "fully_played": False,
                                    "resume_position_ms": 900_000,
                                },
                            },
                        },
                        # Saved episode from an unfollowed show
                        {
                            "added_at": now.isoformat(),
                            "episode": {
                                "id": "ep-saved-unfollowed",
                                "name": "AI Agents in Production",
                                "description": "Practical lessons.",
                                "duration_ms": 2_400_000,
                                "release_date": recent_date,
                                "external_urls": {
                                    "spotify": "https://open.spotify.com/episode/ep-saved-unfollowed"
                                },
                                "show": {
                                    "id": "show-unfollowed",
                                    "name": "Latent Space",
                                    "publisher": "Swyx",
                                    "external_urls": {
                                        "spotify": "https://open.spotify.com/show/show-unfollowed"
                                    },
                                    "images": [{"url": "https://img.spotify.com/ls.jpg"}],
                                },
                                "resume_point": {
                                    "fully_played": True,
                                    "resume_position_ms": 2_400_000,
                                },
                            },
                        },
                    ],
                    "next": None,
                },
            )
        return httpx.Response(404)

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as http:
        res = await sync_spotify_podcasts(db_session, client=http)

    assert res["synced"] is True
    assert res["connected"] is True
    assert res["shows_scanned"] == 2
    assert res["created"] == 2  # ep-inprog + ep-saved-unfollowed
    assert res["updated"] == 1  # ep-cross merged into existing Apple Podcasts item
    assert res["skipped"] == 0
    assert res["filtered_out"] == 0

    # Verify page=2 of show-old was NOT fetched due to early cutoff
    assert not any("page=2" in u for u in requested_urls)

    items = (
        db_session.query(LeisureItem)
        .filter(LeisureItem.category == LeisureCategory.PODCAST.value)
        .all()
    )
    assert len(items) == 3  # No duplicate for Distributed Systems 101!

    by_title = {i.title: i for i in items}
    assert by_title["Distributed Systems 101"].source == "apple_podcasts"
    assert by_title["Distributed Systems 101"].status == LeisureStatus.COMPLETED.value
    assert by_title["Distributed Systems 101"].completed_at is not None

    inprog = by_title["Event Sourcing Patterns"]
    assert inprog.source == "spotify"
    assert inprog.external_id == "spotify:episode:ep-inprog"
    assert inprog.status == LeisureStatus.IN_PROGRESS.value
    assert inprog.progress_note == "15/60 min (25%)"
    assert inprog.show_title == "Tech Deep Dive"

    saved = by_title["AI Agents in Production"]
    assert saved.source == "spotify"
    assert saved.external_id == "spotify:episode:ep-saved-unfollowed"
    assert saved.show_title == "Latent Space"
    assert saved.creator == "Swyx"
    assert saved.status == LeisureStatus.COMPLETED.value
    assert saved.external_metadata["artwork_url"] == "https://img.spotify.com/ls.jpg"


@pytest.mark.anyio
async def test_spotify_rate_limit_429_retry_and_cap(db_session, monkeypatch):
    _configure_spotify(monkeypatch)
    now = datetime.now(UTC)
    conn = MediaConnection(
        provider="spotify",
        account_id="u-rl",
        scopes=list(SPOTIFY_SCOPES),
        encrypted_access_token=encrypt_secret("valid-tok"),
        encrypted_refresh_token=encrypt_secret("ref-tok"),
        token_expiry=now + timedelta(hours=1),
        settings_json={"sync_podcasts": True, "sync_music": False},
    )
    db_session.add(conn)
    db_session.commit()

    sleeps: list[float] = []

    async def _fake_sleep(delay: float) -> None:
        sleeps.append(delay)

    monkeypatch.setattr("app.services.spotify.asyncio.sleep", _fake_sleep)

    attempts = {"shows": 0}

    def handler(request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        if "/v1/me/shows" in url:
            attempts["shows"] += 1
            if attempts["shows"] == 1:
                return httpx.Response(429, headers={"Retry-After": "120"})
            return httpx.Response(200, json={"items": [], "next": None})
        if "/v1/me/episodes" in url:
            return httpx.Response(200, json={"items": [], "next": None})
        return httpx.Response(404)

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as http:
        res = await sync_spotify_podcasts(db_session, client=http)

    assert res["synced"] is True
    assert attempts["shows"] == 2
    assert sleeps == [5.0]  # 120s capped at 5s


@pytest.mark.anyio
async def test_spotify_rate_limit_exhausted_records_error(db_session, monkeypatch):
    _configure_spotify(monkeypatch)
    now = datetime.now(UTC)
    conn = MediaConnection(
        provider="spotify",
        account_id="u-rl-fail",
        scopes=list(SPOTIFY_SCOPES),
        encrypted_access_token=encrypt_secret("valid-tok"),
        token_expiry=now + timedelta(hours=1),
        settings_json={},
    )
    db_session.add(conn)
    db_session.commit()

    async def _fake_sleep(_delay: float) -> None:
        return None

    monkeypatch.setattr("app.services.spotify.asyncio.sleep", _fake_sleep)

    def handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(429, headers={"Retry-After": "1"})

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as http:
        with pytest.raises(SpotifyServiceError, match="429"):
            await sync_spotify_podcasts(db_session, client=http)

    db_session.refresh(conn)
    assert conn.last_sync_status == "error"
    assert conn.last_sync_error is not None
    assert "429" in conn.last_sync_error


def test_spotify_sync_endpoint_if_stale_and_disconnect(client, db_session, monkeypatch):
    _configure_spotify(monkeypatch)

    # Disconnected: if_stale=false -> 404; if_stale=true -> 200 noiseless
    assert client.post("/api/v1/integrations/spotify/sync").status_code == 404
    res_disc = client.post("/api/v1/integrations/spotify/sync?if_stale=true")
    assert res_disc.status_code == 200
    assert res_disc.json()["connected"] is False
    assert res_disc.json()["synced"] is False

    # Connect Spotify with a fresh last_synced_at (< 6h)
    now = datetime.now(UTC)
    conn = MediaConnection(
        provider="spotify",
        account_id="u-stale",
        display_name="Stale Tester",
        scopes=list(SPOTIFY_SCOPES),
        encrypted_access_token=encrypt_secret("valid-tok"),
        encrypted_refresh_token=encrypt_secret("ref-tok"),
        token_expiry=now + timedelta(hours=1),
        last_synced_at=now - timedelta(hours=1),
        last_sync_status="ok",
        settings_json={"sync_podcasts": True, "sync_music": False},
    )
    db_session.add(conn)
    db_session.commit()

    calls = {"count": 0}

    def handler(request: httpx.Request) -> httpx.Response:
        calls["count"] += 1
        url = str(request.url)
        if "/v1/me/shows" in url:
            return httpx.Response(200, json={"items": [], "next": None})
        if "/v1/me/episodes" in url:
            return httpx.Response(
                200,
                json={
                    "items": [
                        {
                            "added_at": now.isoformat(),
                            "episode": {
                                "id": "ep-keep",
                                "name": "Keep After Disconnect",
                                "duration_ms": 1_800_000,
                                "release_date": now.date().isoformat(),
                                "show": {"id": "sh-k", "name": "Keeper Show"},
                                "resume_point": {"fully_played": True, "resume_position_ms": 0},
                            },
                        }
                    ],
                    "next": None,
                },
            )
        return httpx.Response(404)

    _patch_spotify_http(monkeypatch, handler)

    # Fresh + if_stale=true -> skips without HTTP calls
    res_fresh = client.post("/api/v1/integrations/spotify/sync?if_stale=true")
    assert res_fresh.status_code == 200
    body_fresh = res_fresh.json()
    assert body_fresh["synced"] is False
    assert body_fresh["skipped_fresh"] is True
    assert body_fresh["connected"] is True
    assert calls["count"] == 0

    # Make stale (> 6h) -> if_stale=true runs sync
    conn.last_synced_at = now - timedelta(hours=8)
    db_session.commit()

    res_stale = client.post("/api/v1/integrations/spotify/sync?if_stale=true")
    assert res_stale.status_code == 200
    body_stale = res_stale.json()
    assert body_stale["synced"] is True
    assert body_stale["skipped_fresh"] is False
    assert body_stale["created"] == 1
    assert calls["count"] > 0

    # Disconnect deletes MediaConnection but keeps synced LeisureItem intact
    del_res = client.delete("/api/v1/integrations/spotify/disconnect")
    assert del_res.status_code == 204
    assert db_session.query(MediaConnection).filter_by(provider="spotify").first() is None
    assert (
        db_session.query(LeisureItem)
        .filter_by(external_id="spotify:episode:ep-keep")
        .count()
        == 1
    )

    # Idempotent second disconnect
    assert client.delete("/api/v1/integrations/spotify/disconnect").status_code == 204


def test_apple_webhook_trigger_spotify_sync_success_and_error_isolation(
    client, db_session, monkeypatch
):
    _configure_spotify(monkeypatch)
    now = datetime.now(UTC)
    token = client.post("/api/v1/integrations/podcasts/apple/token/rotate").json()["token"]

    conn = MediaConnection(
        provider="spotify",
        account_id="u-hook",
        scopes=list(SPOTIFY_SCOPES),
        encrypted_access_token=encrypt_secret("valid-tok"),
        token_expiry=now + timedelta(hours=1),
        settings_json={"sync_podcasts": True, "sync_music": False},
    )
    db_session.add(conn)
    db_session.commit()

    # 1. Success path
    def ok_handler(request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        if "/v1/me/shows" in url:
            return httpx.Response(200, json={"items": [], "next": None})
        if "/v1/me/episodes" in url:
            return httpx.Response(
                200,
                json={
                    "items": [
                        {
                            "added_at": now.isoformat(),
                            "episode": {
                                "id": "ep-from-hook",
                                "name": "Hook Triggered Episode",
                                "duration_ms": 1_800_000,
                                "release_date": now.date().isoformat(),
                                "show": {"id": "sh-h", "name": "Hook Show"},
                                "resume_point": {"fully_played": True, "resume_position_ms": 0},
                            },
                        }
                    ],
                    "next": None,
                },
            )
        return httpx.Response(404)

    _patch_spotify_http(monkeypatch, ok_handler)

    res_ok = client.post(
        "/api/v1/integrations/podcasts/apple/sync",
        json={"episodes": [], "trigger_spotify_sync": True},
        headers={"Authorization": f"Bearer {token}"},
    )
    assert res_ok.status_code == 200
    data_ok = res_ok.json()
    assert data_ok["accepted"] is True
    assert data_ok["spotify_sync"]["synced"] is True
    assert data_ok["spotify_sync"]["created"] == 1

    # 2. Error isolation: Spotify 500 must NOT fail Apple Podcasts ingestion
    def fail_handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(500, json={"error": {"message": "Spotify down"}})

    _patch_spotify_http(monkeypatch, fail_handler)

    res_err = client.post(
        "/api/v1/integrations/podcasts/apple/sync",
        json={
            "episodes": [
                {
                    "external_id": "apple-still-works",
                    "show_title": "Apple Show",
                    "episode_title": "Survives Spotify Failure",
                    "duration_seconds": 1800,
                    "playhead_seconds": 1800,
                    "is_completed": True,
                    "last_played_at": now.isoformat(),
                }
            ],
            "trigger_spotify_sync": True,
        },
        headers={"Authorization": f"Bearer {token}"},
    )
    assert res_err.status_code == 200
    data_err = res_err.json()
    assert data_err["accepted"] is True
    assert data_err["created"] == 1
    assert data_err["spotify_sync"]["synced"] is False
    assert data_err["spotify_sync"]["error"]


def test_maybe_sync_spotify_if_stale_sync_helper(db_session, monkeypatch):
    _configure_spotify(monkeypatch)
    now = datetime.now(UTC)

    # Disconnected -> None
    assert maybe_sync_spotify_if_stale_sync(db_session) is None

    # Connected & fresh -> None (zero network calls)
    conn = MediaConnection(
        provider="spotify",
        account_id="u-mcp",
        scopes=list(SPOTIFY_SCOPES),
        encrypted_access_token=encrypt_secret("valid-tok"),
        token_expiry=now + timedelta(hours=1),
        last_synced_at=now - timedelta(minutes=30),
        last_sync_status="ok",
        settings_json={},
    )
    db_session.add(conn)
    db_session.commit()

    assert maybe_sync_spotify_if_stale_sync(db_session) is None

    # Connected & stale -> runs sync
    conn.last_synced_at = now - timedelta(hours=10)
    db_session.commit()

    def ok_handler(request: httpx.Request) -> httpx.Response:
        if "/v1/me/shows" in str(request.url) or "/v1/me/episodes" in str(request.url):
            return httpx.Response(200, json={"items": [], "next": None})
        return httpx.Response(404)

    _patch_spotify_http(monkeypatch, ok_handler)
    res = maybe_sync_spotify_if_stale_sync(db_session)
    assert res is not None
    assert res["synced"] is True

    # Error is swallowed cleanly (returns None, never raises)
    conn.last_synced_at = now - timedelta(hours=10)
    db_session.commit()

    def boom_handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(500)

    _patch_spotify_http(monkeypatch, boom_handler)
    assert maybe_sync_spotify_if_stale_sync(db_session) is None


def test_spotify_reconnect_preserves_settings_and_auth_boundaries(
    client, db_session, monkeypatch
):
    _configure_spotify(monkeypatch)
    now = datetime.now(UTC)

    # Pre-existing connection with custom settings_json
    existing = MediaConnection(
        provider="spotify",
        account_id="u-prev",
        display_name="Old Name",
        scopes=["user-library-read"],
        encrypted_access_token=encrypt_secret("old-acc"),
        encrypted_refresh_token=encrypt_secret("old-ref"),
        token_expiry=now - timedelta(hours=1),
        settings_json={"sync_podcasts": True, "sync_music": True},
        last_sync_status="error",
        last_sync_error="previous error",
    )
    db_session.add(existing)
    db_session.commit()

    def handler(request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        if url == "https://accounts.spotify.com/api/token":
            return httpx.Response(
                200,
                json={
                    "access_token": "new-acc",
                    "expires_in": 3600,
                    "scope": " ".join(SPOTIFY_SCOPES),
                },
            )
        if url == "https://api.spotify.com/v1/me":
            return httpx.Response(
                200,
                json={"id": "u-prev", "display_name": "Updated Name", "email": "new@example.com"},
            )
        if "/v1/me/shows" in url or "/v1/me/episodes" in url:
            return httpx.Response(200, json={"items": [], "next": None})
        return httpx.Response(404)

    _patch_spotify_http(monkeypatch, handler)
    state = sign_user_oauth_state("spotify", get_current_user_id(db_session))
    cb = client.get(
        f"/api/v1/integrations/spotify/oauth/callback?code=reauth&state={state}",
        follow_redirects=False,
    )
    assert cb.status_code == 307
    assert cb.headers["location"].endswith("?spotify=connected")

    db_session.refresh(existing)
    assert existing.display_name == "Updated Name"
    assert existing.email == "new@example.com"
    assert decrypt_secret(existing.encrypted_access_token, user_id=existing.user_id) == "new-acc"
    # Existing refresh token preserved if Spotify didn't return a new one
    assert decrypt_secret(existing.encrypted_refresh_token or "", user_id=existing.user_id) == "old-ref"
    # Custom settings_json preserved on reconnect
    assert existing.settings_json == {"sync_podcasts": True, "sync_music": True}
    assert existing.last_sync_error is None

    # Sync API error returns 502
    _patch_spotify_http(monkeypatch, lambda _req: httpx.Response(503))
    err_sync = client.post("/api/v1/integrations/spotify/sync")
    assert err_sync.status_code == 502

    # Auth enforcement when an auth provider is active
    from fastapi import HTTPException, status

    def _reject_unauthenticated(_req, _db):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing or invalid authorization header",
        )

    monkeypatch.setattr("app.core.extensions._auth_provider", _reject_unauthenticated)

    assert client.get("/api/v1/integrations/spotify/oauth/start").status_code == 401
    assert client.post("/api/v1/integrations/spotify/sync").status_code == 401
    assert client.delete("/api/v1/integrations/spotify/disconnect").status_code == 401
    # Public callback stays reachable without bearer auth
    pub_cb = client.get(
        "/api/v1/integrations/spotify/oauth/callback?error=access_denied",
        follow_redirects=False,
    )
    assert pub_cb.status_code == 307


def test_google_calendar_rejects_spotify_state_and_corrupted_token_isolation(
    client, db_session, monkeypatch
):
    _configure_spotify(monkeypatch)

    # 1. Google Calendar callback must reject Spotify-signed OAuth state
    spotify_state = sign_oauth_state("spotify")
    cal_cb = client.get(
        f"/api/v1/calendar/oauth/callback?code=abc&state={spotify_state}",
        follow_redirects=False,
    )
    assert cal_cb.status_code == 307
    assert "calendar=error" in cal_cb.headers["location"]
    assert "reason=invalid_state" in cal_cb.headers["location"]

    # 2. Corrupted Fernet token in MediaConnection records error and does not crash Apple webhook
    bad_conn = MediaConnection(
        provider="spotify",
        account_id="bad-user",
        display_name="Corrupted",
        scopes=list(SPOTIFY_SCOPES),
        encrypted_access_token="not-a-valid-fernet-token",
        encrypted_refresh_token="also-invalid",
        token_expiry=datetime.now(UTC) + timedelta(hours=1),
        settings_json={"sync_podcasts": True, "sync_music": False},
    )
    db_session.add(bad_conn)
    db_session.commit()

    sync_res = client.post("/api/v1/integrations/spotify/sync")
    assert sync_res.status_code == 502
    db_session.refresh(bad_conn)
    assert bad_conn.last_sync_status == "error"
    assert bad_conn.last_sync_error is not None

    webhook_token = client.post("/api/v1/integrations/podcasts/apple/token/rotate").json()["token"]
    apple_res = client.post(
        "/api/v1/integrations/podcasts/apple/sync",
        json={
            "episodes": [
                {
                    "external_id": "apple:still-works",
                    "show_title": "Indagini",
                    "episode_title": "Caso 1",
                    "duration_seconds": 2400,
                    "playhead_seconds": 2400,
                    "is_completed": True,
                    "last_played_at": datetime.now(UTC).isoformat(),
                }
            ],
            "trigger_spotify_sync": True,
        },
        headers={"Authorization": f"Bearer {webhook_token}"},
    )
    assert apple_res.status_code == 200
    body = apple_res.json()
    assert body["accepted"] is True
    assert body["created"] == 1
    assert body["spotify_sync"]["synced"] is False
    assert body["spotify_sync"]["error"]


