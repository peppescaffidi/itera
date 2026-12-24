from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel


class SpotifyOAuthStartOut(BaseModel):
    auth_url: str


class SpotifySyncOut(BaseModel):
    synced: bool
    skipped_fresh: bool = False
    connected: bool = True
    created: int = 0
    updated: int = 0
    skipped: int = 0
    filtered_out: int = 0
    shows_scanned: int = 0
    last_synced_at: datetime | None = None
    error: str | None = None
