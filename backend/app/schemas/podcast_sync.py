from __future__ import annotations

import math
from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field, field_validator


def _coerce_optional_non_neg_int(value: Any) -> int | None:
    if value is None:
        return None
    if isinstance(value, bool):
        raise ValueError("Boolean is not a valid integer duration")
    if isinstance(value, float):
        if not math.isfinite(value):
            raise ValueError("Duration must be finite")
        return round(value)
    return value


class PodcastSyncCountsOut(BaseModel):
    created: int = 0
    updated: int = 0
    skipped: int = 0
    filtered_out: int = 0


class ApplePodcastsStatusOut(BaseModel):
    enabled: bool
    webhook_configured: bool
    webhook_url: str
    webhook_token_masked: str = ""
    last_synced_at: datetime | None = None
    last_counts: PodcastSyncCountsOut | None = None
    client_hostname: str | None = None


class SpotifyStatusOut(BaseModel):
    configured: bool
    connected: bool
    display_name: str | None = None
    email: str | None = None
    scopes: list[str] = Field(default_factory=list)
    music_ready: bool = False
    last_synced_at: datetime | None = None
    last_sync_status: str | None = None
    last_sync_error: str | None = None


class PodcastSyncFiltersOut(BaseModel):
    lookback_days: int
    min_played_seconds: int
    min_played_pct: int


class PodcastIntegrationsStatusOut(BaseModel):
    apple_podcasts: ApplePodcastsStatusOut
    spotify: SpotifyStatusOut
    filters: PodcastSyncFiltersOut


class PodcastSyncSettingsUpdate(BaseModel):
    apple_podcasts_enabled: bool | None = None
    lookback_days: int | None = None
    min_played_seconds: int | None = None
    min_played_pct: int | None = None


class AppleWebhookTokenRotateOut(BaseModel):
    token: str
    token_masked: str
    webhook_url: str


class ApplePodcastEpisodeIn(BaseModel):
    external_id: str = Field(..., min_length=1, max_length=255)
    show_title: str = Field(..., min_length=1, max_length=300)
    episode_title: str = Field(..., min_length=1, max_length=500)
    creator: str | None = Field(default=None, max_length=250)
    description: str | None = None
    url: str | None = Field(default=None, max_length=1000)
    duration_seconds: int | None = Field(default=None, ge=0)
    playhead_seconds: int | None = Field(default=None, ge=0)
    is_completed: bool = False
    last_played_at: datetime | None = None
    published_at: datetime | None = None
    genres: list[str] = Field(default_factory=list)
    show_id: str | None = Field(default=None, max_length=255)
    show_url: str | None = Field(default=None, max_length=1000)
    artwork_url: str | None = Field(default=None, max_length=1000)

    @field_validator("external_id", "show_title", "episode_title")
    @classmethod
    def must_not_be_blank(cls, v: str) -> str:
        stripped = v.strip()
        if not stripped:
            raise ValueError("Field cannot be blank")
        return stripped

    @field_validator("duration_seconds", "playhead_seconds", mode="before")
    @classmethod
    def coerce_seconds(cls, v: Any) -> int | None:
        return _coerce_optional_non_neg_int(v)


class ApplePodcastSyncRequest(BaseModel):
    episodes: list[ApplePodcastEpisodeIn] = Field(default_factory=list, max_length=500)
    trigger_spotify_sync: bool = False
    client_info: dict[str, Any] | None = None


class ApplePodcastSyncOut(BaseModel):
    accepted: bool
    reason: str | None = None
    created: int = 0
    updated: int = 0
    skipped: int = 0
    filtered_out: int = 0
    synced_at: datetime | None = None
    spotify_sync: dict[str, Any] | None = None
