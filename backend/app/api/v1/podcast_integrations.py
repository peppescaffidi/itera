from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from pydantic import ValidationError
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.crypto import mask_secret
from app.core.database import get_db
from app.models.media_connection import MediaConnection
from app.schemas.podcast_sync import (
    ApplePodcastsStatusOut,
    ApplePodcastSyncOut,
    ApplePodcastSyncRequest,
    AppleWebhookTokenRotateOut,
    PodcastIntegrationsStatusOut,
    PodcastSyncCountsOut,
    PodcastSyncFiltersOut,
    PodcastSyncSettingsUpdate,
    SpotifyStatusOut,
)
from app.services.podcast_sync import (
    NormalizedPodcastEpisode,
    get_masked_podcast_webhook_token,
    get_podcast_sync_settings,
    get_podcast_sync_state,
    rotate_podcast_webhook_token,
    save_podcast_sync_state,
    update_podcast_sync_settings,
    upsert_podcast_episodes,
    verify_podcast_webhook_request,
)

router = APIRouter(prefix="/integrations/podcasts", tags=["podcast-integrations"])
public_router = APIRouter(prefix="/integrations/podcasts", tags=["podcast-integrations"])

_SPOTIFY_MUSIC_SCOPES = {"user-read-recently-played", "user-top-read"}


def _build_apple_webhook_url(request: Request) -> str:
    configured = settings.public_backend_url.strip().rstrip("/")
    if configured:
        return f"{configured}/api/v1/integrations/podcasts/apple/sync"
    try:
        return str(request.url_for("apple_podcasts_sync"))
    except Exception:
        return f"{str(request.base_url).rstrip('/')}/api/v1/integrations/podcasts/apple/sync"


def _parse_optional_iso(raw: Any) -> datetime | None:
    if isinstance(raw, datetime):
        return raw if raw.tzinfo else raw.replace(tzinfo=UTC)
    if isinstance(raw, str) and raw.strip():
        try:
            parsed = datetime.fromisoformat(raw.replace("Z", "+00:00"))
            return parsed if parsed.tzinfo else parsed.replace(tzinfo=UTC)
        except ValueError:
            return None
    return None


def _build_status_out(db: Session, request: Request) -> PodcastIntegrationsStatusOut:
    cfg = get_podcast_sync_settings(db)
    webhook_configured, webhook_token_masked = get_masked_podcast_webhook_token(db)
    state = get_podcast_sync_state(db)

    raw_counts = state.get("last_counts")
    last_counts = PodcastSyncCountsOut.model_validate(raw_counts) if raw_counts else None

    apple_status = ApplePodcastsStatusOut(
        enabled=cfg["apple_podcasts_enabled"],
        webhook_configured=webhook_configured,
        webhook_url=_build_apple_webhook_url(request),
        webhook_token_masked=webhook_token_masked,
        last_synced_at=_parse_optional_iso(state.get("last_synced_at")),
        last_counts=last_counts,
        client_hostname=state.get("client_hostname"),
    )

    spotify_configured = bool(
        settings.spotify_client_id.strip() and settings.spotify_client_secret.strip()
    )
    spotify_conn = db.scalar(
        select(MediaConnection).where(MediaConnection.provider == "spotify")
    )

    if spotify_conn is not None:
        scopes = [str(s) for s in (spotify_conn.scopes or [])]
        spotify_status = SpotifyStatusOut(
            configured=spotify_configured,
            connected=True,
            display_name=spotify_conn.display_name,
            email=spotify_conn.email,
            scopes=scopes,
            music_ready=_SPOTIFY_MUSIC_SCOPES.issubset(set(scopes)),
            last_synced_at=_parse_optional_iso(spotify_conn.last_synced_at),
            last_sync_status=spotify_conn.last_sync_status,
            last_sync_error=spotify_conn.last_sync_error,
        )
    else:
        spotify_status = SpotifyStatusOut(
            configured=spotify_configured,
            connected=False,
        )

    filters = PodcastSyncFiltersOut(
        lookback_days=cfg["lookback_days"],
        min_played_seconds=cfg["min_played_seconds"],
        min_played_pct=cfg["min_played_pct"],
    )

    return PodcastIntegrationsStatusOut(
        apple_podcasts=apple_status,
        spotify=spotify_status,
        filters=filters,
    )


async def _maybe_trigger_spotify_sync(db: Session) -> dict[str, Any] | None:
    """Trigger Spotify podcast sync on Apple webhook request; never fails Apple sync."""
    from app.services import spotify as spotify_service

    if not spotify_service.is_spotify_configured():
        return None
    try:
        return await spotify_service.sync_spotify_podcasts(db, if_stale=False)
    except Exception as exc:
        return {"synced": False, "error": str(exc)[:500]}


@router.get("/status", response_model=PodcastIntegrationsStatusOut)
def get_podcast_integrations_status(
    request: Request, db: Session = Depends(get_db)
) -> PodcastIntegrationsStatusOut:
    """Return unified status for Apple Podcasts webhook, Spotify connection, and sync filters."""
    return _build_status_out(db, request)


@router.patch("/settings", response_model=PodcastIntegrationsStatusOut)
def update_podcast_integrations_settings(
    payload: PodcastSyncSettingsUpdate,
    request: Request,
    db: Session = Depends(get_db),
) -> PodcastIntegrationsStatusOut:
    """Update podcast sync toggle and anti-noise filter thresholds (clamped)."""
    update_podcast_sync_settings(
        db,
        apple_podcasts_enabled=payload.apple_podcasts_enabled,
        lookback_days=payload.lookback_days,
        min_played_seconds=payload.min_played_seconds,
        min_played_pct=payload.min_played_pct,
    )
    return _build_status_out(db, request)


@router.post("/apple/token/rotate", response_model=AppleWebhookTokenRotateOut)
def rotate_apple_podcasts_webhook_token(
    request: Request, db: Session = Depends(get_db)
) -> AppleWebhookTokenRotateOut:
    """Generate and encrypt a fresh Apple Podcasts webhook token, returning plaintext once."""
    token, _ = rotate_podcast_webhook_token(db)
    return AppleWebhookTokenRotateOut(
        token=token,
        token_masked=mask_secret(token),
        webhook_url=_build_apple_webhook_url(request),
    )


@public_router.post(
    "/apple/sync",
    response_model=ApplePodcastSyncOut,
    name="apple_podcasts_sync",
)
async def apple_podcasts_webhook_sync(
    request: Request, db: Session = Depends(get_db)
) -> ApplePodcastSyncOut:
    """Receive Apple Podcasts episode progress batches authenticated via webhook Bearer token."""
    ok, reason = verify_podcast_webhook_request(db, request)
    if not ok:
        if reason == "unconfigured":
            raise HTTPException(
                status_code=403, detail="Apple Podcasts webhook token is not configured"
            )
        raise HTTPException(status_code=401, detail="Invalid or missing webhook token")

    cfg = get_podcast_sync_settings(db)
    if not cfg["apple_podcasts_enabled"]:
        return ApplePodcastSyncOut(
            accepted=False,
            reason="disabled",
            created=0,
            updated=0,
            skipped=0,
            filtered_out=0,
            synced_at=None,
            spotify_sync=None,
        )

    try:
        raw_body = await request.json()
    except Exception as exc:
        raise HTTPException(status_code=400, detail="Invalid JSON payload") from exc

    try:
        payload = ApplePodcastSyncRequest.model_validate(raw_body)
    except ValidationError as exc:
        raise RequestValidationError(exc.errors()) from exc

    normalized = [
        NormalizedPodcastEpisode(
            source="apple_podcasts",
            external_id=ep.external_id,
            show_title=ep.show_title,
            episode_title=ep.episode_title,
            creator=ep.creator,
            description=ep.description,
            url=ep.url,
            duration_seconds=ep.duration_seconds,
            playhead_seconds=ep.playhead_seconds,
            is_completed=ep.is_completed,
            last_played_at=ep.last_played_at,
            published_at=ep.published_at,
            genres=ep.genres,
            show_id=ep.show_id,
            show_url=ep.show_url,
            artwork_url=ep.artwork_url,
        )
        for ep in payload.episodes
    ]

    stats = upsert_podcast_episodes(db, normalized)
    synced_at = datetime.now(UTC)

    client_hostname: str | None = None
    if isinstance(payload.client_info, dict):
        raw_host = payload.client_info.get("hostname")
        if isinstance(raw_host, str) and raw_host.strip():
            client_hostname = raw_host.strip()

    save_podcast_sync_state(
        db,
        last_synced_at=synced_at,
        stats=stats,
        client_hostname=client_hostname,
        commit=True,
    )

    spotify_sync: dict[str, Any] | None = None
    if payload.trigger_spotify_sync:
        spotify_sync = await _maybe_trigger_spotify_sync(db)

    return ApplePodcastSyncOut(
        accepted=True,
        created=stats.created,
        updated=stats.updated,
        skipped=stats.skipped,
        filtered_out=stats.filtered_out,
        synced_at=synced_at,
        spotify_sync=spotify_sync,
    )
