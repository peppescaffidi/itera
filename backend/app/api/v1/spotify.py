from __future__ import annotations

import contextlib
from urllib.parse import quote

from fastapi import APIRouter, Depends, HTTPException, Query, status
from fastapi.responses import RedirectResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.auth import get_current_user
from app.core.config import settings
from app.core.crypto import sign_user_oauth_state, verify_user_oauth_state
from app.core.database import get_db, set_rls_user_context
from app.models.media_connection import MediaConnection
from app.models.user import User
from app.schemas.spotify import SpotifyOAuthStartOut, SpotifySyncOut
from app.services.spotify import (
    SpotifyServiceError,
    build_spotify_oauth_url,
    exchange_code_and_connect,
    is_spotify_configured,
    sync_spotify_podcasts,
)

router = APIRouter(prefix="/integrations/spotify", tags=["spotify-integration"])
public_router = APIRouter(prefix="/integrations/spotify", tags=["spotify-integration"])


@router.get("/oauth/start", response_model=SpotifyOAuthStartOut)
def start_spotify_oauth(user: User = Depends(get_current_user)) -> SpotifyOAuthStartOut:
    """Generate a Spotify OAuth2 authorization URL with signed state."""
    if not is_spotify_configured():
        raise HTTPException(
            status_code=400,
            detail=(
                "Spotify non configurato: imposta SPOTIFY_CLIENT_ID e "
                "SPOTIFY_CLIENT_SECRET in .env"
            ),
        )
    state = sign_user_oauth_state("spotify", user.id)
    return SpotifyOAuthStartOut(auth_url=build_spotify_oauth_url(state))


@public_router.get("/oauth/callback")
async def spotify_oauth_callback(
    code: str | None = Query(default=None),
    state: str | None = Query(default=None),
    error: str | None = Query(default=None),
    db: Session = Depends(get_db),
) -> RedirectResponse:
    """Handle Spotify OAuth2 callback, store encrypted tokens, run initial sync, and redirect."""
    base_redirect = f"{settings.frontend_url.rstrip('/')}/settings"
    if error:
        return RedirectResponse(url=f"{base_redirect}?spotify=error&reason={quote(error)}")
    user_id = verify_user_oauth_state(state or "", expected_purpose="spotify")
    if not code or user_id is None:
        return RedirectResponse(url=f"{base_redirect}?spotify=error&reason=invalid_state")

    set_rls_user_context(db, user_id)

    try:
        await exchange_code_and_connect(db, code)
    except SpotifyServiceError as exc:
        return RedirectResponse(url=f"{base_redirect}?spotify=error&reason={quote(str(exc))}")

    # Initial sync is best-effort: connection still succeeds if Spotify sync fails transiently
    with contextlib.suppress(SpotifyServiceError):
        await sync_spotify_podcasts(db, if_stale=False)

    return RedirectResponse(url=f"{base_redirect}?spotify=connected")


@router.post("/sync", response_model=SpotifySyncOut)
async def sync_spotify(
    if_stale: bool = Query(default=False),
    db: Session = Depends(get_db),
) -> SpotifySyncOut:
    """Sync Spotify podcast listening progress (optionally skipping if recently synced)."""
    conn = db.scalar(select(MediaConnection).where(MediaConnection.provider == "spotify"))
    if conn is None:
        if if_stale:
            return SpotifySyncOut(synced=False, skipped_fresh=False, connected=False)
        raise HTTPException(status_code=404, detail="Spotify non collegato")

    try:
        result = await sync_spotify_podcasts(db, if_stale=if_stale)
    except SpotifyServiceError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc

    return SpotifySyncOut.model_validate(result)


@router.delete("/disconnect", status_code=status.HTTP_204_NO_CONTENT)
def disconnect_spotify(db: Session = Depends(get_db)) -> None:
    """Disconnect Spotify OAuth2 while preserving synced podcast LeisureItem records."""
    conn = db.scalar(select(MediaConnection).where(MediaConnection.provider == "spotify"))
    if conn is not None:
        db.delete(conn)
        db.commit()
