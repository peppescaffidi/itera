from __future__ import annotations

import asyncio
from datetime import UTC, date, datetime, timedelta
from typing import Any
from urllib.parse import urlencode

import httpx
from cryptography.fernet import InvalidToken
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.crypto import decrypt_secret, encrypt_secret
from app.core.database import get_current_user_id
from app.models.media_connection import MediaConnection
from app.services.podcast_sync import (
    NormalizedPodcastEpisode,
    get_podcast_sync_settings,
    upsert_podcast_episodes,
)

SPOTIFY_AUTH_URL = "https://accounts.spotify.com/authorize"
SPOTIFY_TOKEN_URL = "https://accounts.spotify.com/api/token"
SPOTIFY_API_BASE = "https://api.spotify.com/v1"
SPOTIFY_SCOPES = [
    "user-library-read",
    "user-read-playback-position",
    "user-read-recently-played",
    "user-top-read",
]
DEFAULT_STALE_HOURS = 6

_DEFAULT_SETTINGS_JSON: dict[str, Any] = {"sync_podcasts": True, "sync_music": False}
_MAX_SHOWS_TO_SCAN = 200
_MAX_EPISODES_PER_SHOW = 200
_MAX_SAVED_EPISODES = 200
_MAX_RETRY_AFTER_SECONDS = 5.0
_TOKEN_REFRESH_BUFFER = timedelta(minutes=5)


class SpotifyServiceError(Exception):
    """Raised when Spotify OAuth2 or Web API operations fail."""


def _ensure_utc(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        return dt.replace(tzinfo=UTC)
    return dt.astimezone(UTC)


def is_spotify_configured() -> bool:
    """Return True when Spotify OAuth2 client ID and secret are configured."""
    return bool(settings.spotify_client_id.strip() and settings.spotify_client_secret.strip())


def build_spotify_oauth_url(state: str) -> str:
    """Build Spotify OAuth2 authorization URL including podcast and music readiness scopes."""
    params = {
        "response_type": "code",
        "client_id": settings.spotify_client_id,
        "redirect_uri": settings.spotify_redirect_uri,
        "scope": " ".join(SPOTIFY_SCOPES),
        "state": state,
        "show_dialog": "false",
    }
    return f"{SPOTIFY_AUTH_URL}?{urlencode(params)}"


def _parse_spotify_release_date(raw: str | None) -> datetime | None:
    if not raw or not isinstance(raw, str):
        return None
    parts = raw.strip().split("-")
    try:
        year = int(parts[0])
        month = int(parts[1]) if len(parts) >= 2 else 1
        day = int(parts[2]) if len(parts) >= 3 else 1
        return datetime(year, month, day, tzinfo=UTC)
    except (ValueError, IndexError):
        return None


def _first_image_url(images: Any) -> str | None:
    if not isinstance(images, list):
        return None
    for img in images:
        if isinstance(img, dict):
            url = img.get("url")
            if isinstance(url, str) and url.strip():
                return url.strip()
    return None


def _episode_to_normalized(
    ep_obj: dict[str, Any], show_obj: dict[str, Any] | None = None
) -> NormalizedPodcastEpisode | None:
    if not isinstance(ep_obj, dict):
        return None

    resume_point = ep_obj.get("resume_point")
    if not isinstance(resume_point, dict):
        return None

    fully_played = bool(resume_point.get("fully_played", False))
    try:
        resume_position_ms = max(0, int(resume_point.get("resume_position_ms") or 0))
    except (TypeError, ValueError):
        resume_position_ms = 0

    if not fully_played and resume_position_ms <= 0:
        return None

    ep_id = ep_obj.get("id")
    ep_name = ep_obj.get("name")
    if not isinstance(ep_id, str) or not ep_id.strip():
        return None
    if not isinstance(ep_name, str) or not ep_name.strip():
        return None

    show = show_obj if isinstance(show_obj, dict) else ep_obj.get("show")
    if not isinstance(show, dict):
        show = {}

    show_id_raw = show.get("id")
    show_name = (
        str(show["name"]).strip()
        if isinstance(show.get("name"), str) and show["name"].strip()
        else "Spotify Podcast"
    )
    show_publisher = (
        str(show["publisher"]).strip()
        if isinstance(show.get("publisher"), str) and show["publisher"].strip()
        else show_name
    )
    show_external_urls = show.get("external_urls")
    show_url = (
        show_external_urls.get("spotify")
        if isinstance(show_external_urls, dict)
        else None
    )

    ep_external_urls = ep_obj.get("external_urls")
    ep_url = (
        ep_external_urls.get("spotify")
        if isinstance(ep_external_urls, dict)
        else None
    )

    raw_duration_ms = ep_obj.get("duration_ms")
    duration_seconds: int | None = None
    if isinstance(raw_duration_ms, (int, float)) and raw_duration_ms > 0:
        duration_seconds = round(raw_duration_ms / 1000)

    if fully_played and resume_position_ms == 0 and duration_seconds is not None:
        playhead_seconds = duration_seconds
    else:
        playhead_seconds = round(resume_position_ms / 1000)

    artwork_url = _first_image_url(ep_obj.get("images")) or _first_image_url(show.get("images"))
    description = ep_obj.get("description") or ep_obj.get("html_description")
    published_at = _parse_spotify_release_date(ep_obj.get("release_date"))

    return NormalizedPodcastEpisode(
        source="spotify",
        external_id=f"spotify:episode:{ep_id.strip()}",
        show_title=show_name,
        episode_title=ep_name.strip(),
        creator=show_publisher,
        description=str(description) if isinstance(description, str) and description else None,
        url=str(ep_url) if isinstance(ep_url, str) and ep_url else None,
        duration_seconds=duration_seconds,
        playhead_seconds=playhead_seconds,
        is_completed=fully_played,
        last_played_at=None,
        published_at=published_at,
        show_id=(
            f"spotify:show:{show_id_raw.strip()}"
            if isinstance(show_id_raw, str) and show_id_raw.strip()
            else None
        ),
        show_url=str(show_url) if isinstance(show_url, str) and show_url else None,
        artwork_url=artwork_url,
    )


async def exchange_code_and_connect(
    db: Session, code: str, *, client: httpx.AsyncClient | None = None
) -> MediaConnection:
    """Exchange Spotify OAuth2 code for tokens, fetch /v1/me, and upsert MediaConnection."""
    owns_client = client is None
    http = client or httpx.AsyncClient(timeout=15.0)
    try:
        try:
            token_resp = await http.post(
                SPOTIFY_TOKEN_URL,
                auth=(settings.spotify_client_id, settings.spotify_client_secret),
                data={
                    "grant_type": "authorization_code",
                    "code": code,
                    "redirect_uri": settings.spotify_redirect_uri,
                },
            )
        except httpx.HTTPError as exc:
            raise SpotifyServiceError(f"Spotify token exchange failed: {exc}") from exc

        if token_resp.status_code >= 400:
            raise SpotifyServiceError(
                f"Spotify token exchange failed ({token_resp.status_code})"
            )

        try:
            token_data = token_resp.json()
        except ValueError as exc:
            raise SpotifyServiceError("Spotify token exchange returned non-JSON payload") from exc
        access_token = token_data.get("access_token")
        if not access_token:
            raise SpotifyServiceError("Spotify token response missing access_token")

        refresh_token = token_data.get("refresh_token")
        expires_in = int(token_data.get("expires_in", 3600))
        expiry = datetime.now(UTC) + timedelta(seconds=expires_in)

        raw_scope = token_data.get("scope")
        scopes = (
            [s for s in str(raw_scope).split() if s]
            if isinstance(raw_scope, str) and raw_scope.strip()
            else list(SPOTIFY_SCOPES)
        )

        account_id: str | None = None
        display_name: str | None = None
        email: str | None = None
        try:
            me_resp = await http.get(
                f"{SPOTIFY_API_BASE}/me",
                headers={"Authorization": f"Bearer {access_token}"},
            )
            if me_resp.status_code < 400:
                me_data = me_resp.json()
                account_id = me_data.get("id")
                display_name = me_data.get("display_name")
                email = me_data.get("email")
        except (httpx.HTTPError, ValueError):
            pass

        uid = get_current_user_id(db)
        conn = db.scalar(select(MediaConnection).where(MediaConnection.provider == "spotify"))
        if conn is None:
            conn = MediaConnection(
                provider="spotify",
                account_id=account_id,
                display_name=display_name,
                email=email,
                scopes=scopes,
                encrypted_access_token=encrypt_secret(access_token, user_id=uid),
                encrypted_refresh_token=(
                    encrypt_secret(refresh_token, user_id=uid) if refresh_token else None
                ),
                token_expiry=expiry,
                settings_json=dict(_DEFAULT_SETTINGS_JSON),
            )
            db.add(conn)
        else:
            conn.account_id = account_id or conn.account_id
            conn.display_name = display_name or conn.display_name
            conn.email = email or conn.email
            conn.scopes = scopes
            conn.encrypted_access_token = encrypt_secret(access_token, user_id=uid)
            if refresh_token:
                conn.encrypted_refresh_token = encrypt_secret(refresh_token, user_id=uid)
            conn.token_expiry = expiry
            if not conn.settings_json:
                conn.settings_json = dict(_DEFAULT_SETTINGS_JSON)
            conn.last_sync_error = None

        db.commit()
        db.refresh(conn)
        return conn
    finally:
        if owns_client:
            await http.aclose()


async def ensure_valid_access_token(
    db: Session, conn: MediaConnection, *, client: httpx.AsyncClient
) -> str:
    """Return a valid Spotify access token, refreshing and persisting if missing/near expiry."""
    uid = conn.user_id or get_current_user_id(db)
    try:
        access_token = decrypt_secret(conn.encrypted_access_token, user_id=uid)
    except InvalidToken as exc:
        raise SpotifyServiceError(
            "Stored Spotify access token could not be decrypted; reconnect Spotify"
        ) from exc
    now = datetime.now(UTC)
    expiry = _ensure_utc(conn.token_expiry) if conn.token_expiry is not None else None

    if expiry is not None and expiry > now + _TOKEN_REFRESH_BUFFER:
        return access_token

    if not conn.encrypted_refresh_token:
        return access_token

    try:
        refresh_token = decrypt_secret(conn.encrypted_refresh_token, user_id=uid)
    except InvalidToken as exc:
        raise SpotifyServiceError(
            "Stored Spotify refresh token could not be decrypted; reconnect Spotify"
        ) from exc
    try:
        resp = await client.post(
            SPOTIFY_TOKEN_URL,
            auth=(settings.spotify_client_id, settings.spotify_client_secret),
            data={
                "grant_type": "refresh_token",
                "refresh_token": refresh_token,
            },
        )
    except httpx.HTTPError as exc:
        raise SpotifyServiceError(f"Spotify token refresh failed: {exc}") from exc

    if resp.status_code >= 400:
        raise SpotifyServiceError(f"Spotify token refresh failed ({resp.status_code})")

    try:
        data = resp.json()
    except ValueError as exc:
        raise SpotifyServiceError("Spotify token refresh returned non-JSON payload") from exc
    new_access = data.get("access_token")
    if not new_access:
        raise SpotifyServiceError("Spotify token refresh response missing access_token")

    expires_in = int(data.get("expires_in", 3600))
    conn.encrypted_access_token = encrypt_secret(new_access, user_id=uid)
    new_refresh = data.get("refresh_token")
    if isinstance(new_refresh, str) and new_refresh.strip():
        conn.encrypted_refresh_token = encrypt_secret(new_refresh.strip(), user_id=uid)
    raw_scope = data.get("scope")
    if isinstance(raw_scope, str) and raw_scope.strip():
        conn.scopes = [s for s in raw_scope.split() if s]
    conn.token_expiry = datetime.now(UTC) + timedelta(seconds=expires_in)
    db.commit()
    return new_access


async def _spotify_get_json(
    client: httpx.AsyncClient,
    url: str,
    headers: dict[str, str],
    *,
    params: dict[str, Any] | None = None,
    max_retries: int = 2,
) -> dict[str, Any]:
    """Perform a GET against Spotify Web API with bounded 429 Retry-After handling."""
    for attempt in range(max_retries + 1):
        try:
            resp = await client.get(url, headers=headers, params=params)
        except httpx.HTTPError as exc:
            raise SpotifyServiceError(f"Spotify API request failed: {exc}") from exc

        if resp.status_code == 429:
            if attempt < max_retries:
                raw_retry = resp.headers.get("Retry-After", "1")
                try:
                    delay = float(raw_retry)
                except (TypeError, ValueError):
                    delay = 1.0
                delay = max(0.0, min(_MAX_RETRY_AFTER_SECONDS, delay))
                await asyncio.sleep(delay)
                continue
            raise SpotifyServiceError("Spotify API rate limit exceeded (429)")

        if resp.status_code >= 400:
            raise SpotifyServiceError(f"Spotify API error ({resp.status_code})")

        try:
            return resp.json()
        except ValueError as exc:
            raise SpotifyServiceError("Spotify API returned non-JSON payload") from exc

    raise SpotifyServiceError("Spotify API request failed after retries")


async def _fetch_followed_shows(
    client: httpx.AsyncClient, headers: dict[str, str]
) -> list[dict[str, Any]]:
    shows: list[dict[str, Any]] = []
    next_url: str | None = f"{SPOTIFY_API_BASE}/me/shows"
    params: dict[str, Any] | None = {"limit": 50}

    while next_url and len(shows) < _MAX_SHOWS_TO_SCAN:
        data = await _spotify_get_json(client, next_url, headers, params=params)
        params = None  # Subsequent pages use Spotify's pre-parameterized `next` URL
        for item in data.get("items") or []:
            if not isinstance(item, dict):
                continue
            show = item.get("show")
            if isinstance(show, dict) and show.get("id"):
                shows.append(show)
                if len(shows) >= _MAX_SHOWS_TO_SCAN:
                    break
        raw_next = data.get("next")
        next_url = str(raw_next) if isinstance(raw_next, str) and raw_next else None

    return shows


async def _collect_show_episodes(
    client: httpx.AsyncClient,
    headers: dict[str, str],
    show: dict[str, Any],
    *,
    cutoff_date: date | None,
    collected: dict[str, NormalizedPodcastEpisode],
) -> None:
    show_id = str(show["id"])
    next_url: str | None = f"{SPOTIFY_API_BASE}/shows/{show_id}/episodes"
    params: dict[str, Any] | None = {"limit": 50}
    seen_for_show = 0

    while next_url and seen_for_show < _MAX_EPISODES_PER_SHOW:
        data = await _spotify_get_json(client, next_url, headers, params=params)
        params = None
        items = data.get("items") or []
        if not items:
            break

        page_had_played = False
        page_all_older = cutoff_date is not None
        saw_valid_item = False

        for ep in items:
            if not isinstance(ep, dict):
                continue
            saw_valid_item = True
            seen_for_show += 1

            if cutoff_date is not None and page_all_older:
                rel_dt = _parse_spotify_release_date(ep.get("release_date"))
                if rel_dt is None or rel_dt.date() >= cutoff_date:
                    page_all_older = False

            norm = _episode_to_normalized(ep, show)
            if norm is not None:
                page_had_played = True
                collected.setdefault(norm.external_id, norm)

            if seen_for_show >= _MAX_EPISODES_PER_SHOW:
                break

        if saw_valid_item and page_all_older and not page_had_played:
            break

        raw_next = data.get("next")
        next_url = str(raw_next) if isinstance(raw_next, str) and raw_next else None


async def _collect_saved_episodes(
    client: httpx.AsyncClient,
    headers: dict[str, str],
    collected: dict[str, NormalizedPodcastEpisode],
) -> None:
    next_url: str | None = f"{SPOTIFY_API_BASE}/me/episodes"
    params: dict[str, Any] | None = {"limit": 50}
    seen = 0

    while next_url and seen < _MAX_SAVED_EPISODES:
        data = await _spotify_get_json(client, next_url, headers, params=params)
        params = None
        items = data.get("items") or []
        if not items:
            break

        for item in items:
            if not isinstance(item, dict):
                continue
            seen += 1
            ep = item.get("episode")
            if isinstance(ep, dict):
                norm = _episode_to_normalized(ep)
                if norm is not None:
                    collected.setdefault(norm.external_id, norm)
            if seen >= _MAX_SAVED_EPISODES:
                break

        raw_next = data.get("next")
        next_url = str(raw_next) if isinstance(raw_next, str) and raw_next else None


def _is_connection_fresh(conn: MediaConnection, *, max_age_hours: int) -> bool:
    if conn.last_synced_at is None or conn.last_sync_status != "ok":
        return False
    age = datetime.now(UTC) - _ensure_utc(conn.last_synced_at)
    return age < timedelta(hours=max_age_hours)


async def sync_spotify_podcasts(
    db: Session,
    *,
    if_stale: bool = False,
    max_age_hours: int = DEFAULT_STALE_HOURS,
    timeout_seconds: float = 20.0,
    client: httpx.AsyncClient | None = None,
) -> dict[str, Any]:
    """Sync played/in-progress Spotify podcast episodes into leisure_items."""
    conn = db.scalar(select(MediaConnection).where(MediaConnection.provider == "spotify"))
    if conn is None:
        return {
            "synced": False,
            "skipped_fresh": False,
            "connected": False,
            "created": 0,
            "updated": 0,
            "skipped": 0,
            "filtered_out": 0,
            "shows_scanned": 0,
            "last_synced_at": None,
            "error": None,
        }

    if if_stale and _is_connection_fresh(conn, max_age_hours=max_age_hours):
        return {
            "synced": False,
            "skipped_fresh": True,
            "connected": True,
            "created": 0,
            "updated": 0,
            "skipped": 0,
            "filtered_out": 0,
            "shows_scanned": 0,
            "last_synced_at": _ensure_utc(conn.last_synced_at).isoformat()
            if conn.last_synced_at
            else None,
            "error": None,
        }

    cfg = get_podcast_sync_settings(db)
    lookback_days = int(cfg["lookback_days"])
    cutoff_date: date | None = (
        (datetime.now(UTC) - timedelta(days=lookback_days + 30)).date()
        if lookback_days > 0
        else None
    )

    owns_client = client is None
    http = client or httpx.AsyncClient(timeout=timeout_seconds)
    try:
        access_token = await ensure_valid_access_token(db, conn, client=http)
        headers = {"Authorization": f"Bearer {access_token}"}

        shows = await _fetch_followed_shows(http, headers)
        collected: dict[str, NormalizedPodcastEpisode] = {}

        for show in shows:
            await _collect_show_episodes(
                http,
                headers,
                show,
                cutoff_date=cutoff_date,
                collected=collected,
            )

        await _collect_saved_episodes(http, headers, collected)

        stats = upsert_podcast_episodes(db, list(collected.values()))
        synced_at = datetime.now(UTC)
        conn.last_synced_at = synced_at
        conn.last_sync_status = "ok"
        conn.last_sync_error = None
        db.commit()

        return {
            "synced": True,
            "skipped_fresh": False,
            "connected": True,
            "created": stats.created,
            "updated": stats.updated,
            "skipped": stats.skipped,
            "filtered_out": stats.filtered_out,
            "shows_scanned": len(shows),
            "last_synced_at": synced_at.isoformat(),
            "error": None,
        }
    except (SpotifyServiceError, httpx.HTTPError) as exc:
        err_msg = str(exc)[:500]
        conn.last_sync_status = "error"
        conn.last_sync_error = err_msg
        db.commit()
        if isinstance(exc, SpotifyServiceError):
            raise
        raise SpotifyServiceError(err_msg) from exc
    finally:
        if owns_client:
            await http.aclose()


def maybe_sync_spotify_if_stale_sync(
    db: Session,
    *,
    max_age_hours: int = DEFAULT_STALE_HOURS,
    timeout_seconds: float = 8.0,
) -> dict[str, Any] | None:
    """Best-effort synchronous staleness check & Spotify sync for sync MCP tools.

    Returns None immediately when Spotify is unconfigured, disconnected, or fresh
    (zero event loop overhead). Swallows all errors so callers never fail.
    """
    if not is_spotify_configured():
        return None

    conn = db.scalar(select(MediaConnection).where(MediaConnection.provider == "spotify"))
    if conn is None or _is_connection_fresh(conn, max_age_hours=max_age_hours):
        return None

    try:
        try:
            asyncio.get_running_loop()
            # Already inside a running event loop in this thread; avoid blocking or
            # sharing the SQLAlchemy Session across threads.
            return None
        except RuntimeError:
            pass

        return asyncio.run(
            sync_spotify_podcasts(
                db,
                if_stale=True,
                max_age_hours=max_age_hours,
                timeout_seconds=timeout_seconds,
            )
        )
    except Exception:
        return None
