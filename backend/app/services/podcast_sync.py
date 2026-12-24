from __future__ import annotations

import hashlib
import re
import secrets
from datetime import UTC, datetime, timedelta
from typing import Any, Literal
from urllib.parse import urlparse

from cryptography.fernet import InvalidToken
from fastapi import Request
from pydantic import BaseModel, Field
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.core.crypto import decrypt_secret, encrypt_secret, mask_secret
from app.core.database import get_current_user_id, set_rls_user_context
from app.models.leisure import LeisureCategory, LeisureItem, LeisureStatus
from app.models.user import UserWebhookToken
from app.schemas.leisure import normalize_tags
from app.services.user_settings import get_user_setting, set_user_setting

PODCAST_SYNC_SETTINGS_KEY = "podcast_sync_settings"
PODCAST_SYNC_STATE_KEY = "podcast_sync_state"

DEFAULT_LOOKBACK_DAYS = 365
DEFAULT_MIN_PLAYED_SECONDS = 180
DEFAULT_MIN_PLAYED_PCT = 10
AUTO_COMPLETE_THRESHOLD_PCT = 92

_HTML_TAG_RE = re.compile(r"<[^>]+>")
_ALLOWED_URL_SCHEMES = ("http", "https")

_PROMOTABLE_STATUSES = (
    LeisureStatus.TO_CONSUME.value,
    LeisureStatus.PAUSED.value,
    LeisureStatus.SUGGESTED.value,
    LeisureStatus.IN_PROGRESS.value,
)
_TERMINAL_STATUSES = (
    LeisureStatus.COMPLETED.value,
    LeisureStatus.DROPPED.value,
)


def _clamp_int(value: Any, low: int, high: int, default: int) -> int:
    try:
        num = int(value)
    except (TypeError, ValueError):
        return default
    return max(low, min(high, num))


def _ensure_utc(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        return dt.replace(tzinfo=UTC)
    return dt.astimezone(UTC)


def _normalize_text(value: str | None) -> str:
    if not value:
        return ""
    return " ".join(value.strip().split()).lower()


def _clean_snippet(raw: str | None, *, max_len: int = 600) -> str | None:
    if not raw:
        return None
    text = _HTML_TAG_RE.sub(" ", raw)
    text = " ".join(text.split())
    if not text:
        return None
    if len(text) <= max_len:
        return text
    return text[: max_len - 1].rstrip() + "…"


def _sanitize_url(raw: str | None) -> str | None:
    if not raw:
        return None
    cleaned = raw.strip()
    if not cleaned:
        return None
    parsed = urlparse(cleaned)
    if parsed.scheme.lower() not in _ALLOWED_URL_SCHEMES or not parsed.netloc:
        return None
    return cleaned[:1000]


def _load_setting_dict(db: Session, key: str) -> dict[str, Any]:
    return dict(get_user_setting(db, key) or {})


def _save_setting_dict(
    db: Session, key: str, value: dict[str, Any], *, commit: bool = True
) -> None:
    set_user_setting(db, key, value, commit=commit)


def _normalize_podcast_settings(raw: dict[str, Any]) -> dict[str, Any]:
    encrypted = raw.get("webhook_token_encrypted")
    return {
        "apple_podcasts_enabled": bool(raw.get("apple_podcasts_enabled", True)),
        "webhook_token_encrypted": str(encrypted) if encrypted else None,
        "lookback_days": _clamp_int(
            raw.get("lookback_days", DEFAULT_LOOKBACK_DAYS),
            0,
            3650,
            DEFAULT_LOOKBACK_DAYS,
        ),
        "min_played_seconds": _clamp_int(
            raw.get("min_played_seconds", DEFAULT_MIN_PLAYED_SECONDS),
            0,
            7200,
            DEFAULT_MIN_PLAYED_SECONDS,
        ),
        "min_played_pct": _clamp_int(
            raw.get("min_played_pct", DEFAULT_MIN_PLAYED_PCT),
            0,
            100,
            DEFAULT_MIN_PLAYED_PCT,
        ),
    }


def get_podcast_sync_settings(db: Session) -> dict[str, Any]:
    """Return normalized podcast sync settings from AppSetting."""
    return _normalize_podcast_settings(_load_setting_dict(db, PODCAST_SYNC_SETTINGS_KEY))


def update_podcast_sync_settings(
    db: Session,
    *,
    apple_podcasts_enabled: bool | None = None,
    lookback_days: int | None = None,
    min_played_seconds: int | None = None,
    min_played_pct: int | None = None,
) -> dict[str, Any]:
    """Update and clamp podcast sync settings while preserving encrypted webhook token."""
    current = get_podcast_sync_settings(db)
    if apple_podcasts_enabled is not None:
        current["apple_podcasts_enabled"] = bool(apple_podcasts_enabled)
    if lookback_days is not None:
        current["lookback_days"] = _clamp_int(lookback_days, 0, 3650, DEFAULT_LOOKBACK_DAYS)
    if min_played_seconds is not None:
        current["min_played_seconds"] = _clamp_int(
            min_played_seconds, 0, 7200, DEFAULT_MIN_PLAYED_SECONDS
        )
    if min_played_pct is not None:
        current["min_played_pct"] = _clamp_int(min_played_pct, 0, 100, DEFAULT_MIN_PLAYED_PCT)
    _save_setting_dict(db, PODCAST_SYNC_SETTINGS_KEY, current, commit=True)
    return current


def get_decrypted_podcast_webhook_token(db: Session) -> str | None:
    """Decrypt and return the configured podcast webhook token, or None if unconfigured."""
    cfg = get_podcast_sync_settings(db)
    encrypted = cfg.get("webhook_token_encrypted")
    if not encrypted:
        return None
    uid = get_current_user_id(db)
    try:
        decrypted = decrypt_secret(str(encrypted), user_id=uid)
    except InvalidToken:
        return None
    return decrypted or None


def get_masked_podcast_webhook_token(db: Session) -> tuple[bool, str]:
    """Return (webhook_configured, masked_token) for API responses."""
    token = get_decrypted_podcast_webhook_token(db)
    if not token:
        return False, ""
    return True, mask_secret(token)


def rotate_podcast_webhook_token(db: Session) -> tuple[str, dict[str, Any]]:
    """Generate a fresh webhook token, store its hash + encrypted copy, and return (plaintext, settings)."""
    uid = get_current_user_id(db)
    if uid is None:
        raise RuntimeError("No active user_id bound to database session")
    plaintext = secrets.token_urlsafe(32)
    token_hash = hashlib.sha256(plaintext.encode("utf-8")).hexdigest()

    db.execute(
        delete(UserWebhookToken).where(
            UserWebhookToken.user_id == uid,
            UserWebhookToken.purpose == "apple_podcasts",
        )
    )
    db.add(
        UserWebhookToken(
            token_hash=token_hash,
            user_id=uid,
            purpose="apple_podcasts",
            token_prefix=mask_secret(plaintext),
            rotated_at=datetime.now(UTC),
        )
    )

    current = get_podcast_sync_settings(db)
    current["webhook_token_encrypted"] = encrypt_secret(plaintext, user_id=uid)
    _save_setting_dict(db, PODCAST_SYNC_SETTINGS_KEY, current, commit=True)
    return plaintext, current


def _extract_podcast_webhook_token(request: Request) -> str | None:
    auth_header = request.headers.get("Authorization", "")
    if auth_header:
        scheme, _, raw_val = auth_header.partition(" ")
        val = raw_val.strip()
        if scheme.lower() == "bearer" and val:
            return val

    x_token = request.headers.get("X-Webhook-Token", "").strip()
    return x_token or None


def verify_podcast_webhook_request(db: Session, request: Request) -> tuple[bool, str | None]:
    """Verify podcast webhook token from Authorization: Bearer or X-Webhook-Token."""
    candidate = _extract_podcast_webhook_token(request)
    if candidate:
        token_hash = hashlib.sha256(candidate.encode("utf-8")).hexdigest()
        token_row = db.scalar(
            select(UserWebhookToken).where(
                UserWebhookToken.token_hash == token_hash,
                UserWebhookToken.purpose == "apple_podcasts",
            )
        )
        if token_row is not None:
            set_rls_user_context(db, token_row.user_id)
            return True, None

        has_any = db.scalar(
            select(UserWebhookToken.token_hash)
            .where(UserWebhookToken.purpose == "apple_podcasts")
            .limit(1)
        )
        return (False, "invalid_token") if has_any else (False, "unconfigured")

    has_any = db.scalar(
        select(UserWebhookToken.token_hash)
        .where(UserWebhookToken.purpose == "apple_podcasts")
        .limit(1)
    )
    if not has_any:
        return False, "unconfigured"
    return False, "missing_token"


def get_podcast_sync_state(db: Session) -> dict[str, Any]:
    """Return persisted last sync state for Apple Podcasts webhook."""
    raw = _load_setting_dict(db, PODCAST_SYNC_STATE_KEY)
    last_counts = raw.get("last_counts")
    if not isinstance(last_counts, dict):
        last_counts = None
    hostname = raw.get("client_hostname")
    return {
        "last_synced_at": raw.get("last_synced_at"),
        "last_counts": dict(last_counts) if last_counts is not None else None,
        "client_hostname": str(hostname) if isinstance(hostname, str) and hostname else None,
    }


def save_podcast_sync_state(
    db: Session,
    *,
    last_synced_at: datetime,
    stats: PodcastSyncStats,
    client_hostname: str | None = None,
    commit: bool = True,
) -> dict[str, Any]:
    """Persist latest Apple Podcasts webhook sync telemetry."""
    prev = get_podcast_sync_state(db)
    resolved_hostname = (
        client_hostname.strip()[:255]
        if isinstance(client_hostname, str) and client_hostname.strip()
        else prev.get("client_hostname")
    )
    state = {
        "last_synced_at": _ensure_utc(last_synced_at).isoformat(),
        "last_counts": {
            "created": stats.created,
            "updated": stats.updated,
            "skipped": stats.skipped,
            "filtered_out": stats.filtered_out,
        },
        "client_hostname": resolved_hostname,
    }
    _save_setting_dict(db, PODCAST_SYNC_STATE_KEY, state, commit=commit)
    return state


class NormalizedPodcastEpisode(BaseModel):
    source: Literal["apple_podcasts", "spotify"]
    external_id: str
    show_title: str
    episode_title: str
    creator: str | None = None
    description: str | None = None
    url: str | None = None
    duration_seconds: int | None = None
    playhead_seconds: int | None = None
    is_completed: bool = False
    last_played_at: datetime | None = None
    published_at: datetime | None = None
    genres: list[str] = Field(default_factory=list)
    show_id: str | None = None
    show_url: str | None = None
    artwork_url: str | None = None


class PodcastSyncStats(BaseModel):
    created: int = 0
    updated: int = 0
    skipped: int = 0
    filtered_out: int = 0


def _merge_tags(existing_tags: list[str] | None, new_genres: list[str]) -> list[str]:
    result = list(existing_tags or [])
    seen = {str(t).lower() for t in result}
    for tag in normalize_tags(new_genres):
        if tag not in seen:
            seen.add(tag)
            result.append(tag)
    return result


def _merge_external_metadata(
    existing_meta: dict[str, Any] | None, new_meta: dict[str, Any]
) -> dict[str, Any]:
    merged = dict(existing_meta or {})
    for key, val in new_meta.items():
        if key == "genres":
            if val:
                merged[key] = list(val)
            elif key not in merged:
                merged[key] = []
        elif val is not None or key not in merged:
            merged[key] = val
    return merged


def upsert_podcast_episodes(
    db: Session,
    episodes: list[NormalizedPodcastEpisode],
    *,
    respect_filters: bool = True,
) -> PodcastSyncStats:
    """Idempotently ingest normalized podcast episodes into leisure_items."""
    stats = PodcastSyncStats()
    if not episodes:
        return stats

    cfg = get_podcast_sync_settings(db)
    now = datetime.now(UTC)

    # Preload podcast items and matching source/external_id items for O(1) deduplication
    existing_rows = db.scalars(
        select(LeisureItem).where(LeisureItem.category == LeisureCategory.PODCAST.value)
    ).all()

    by_source_ext: dict[tuple[str, str], LeisureItem] = {}
    by_show_title: dict[tuple[str, str], LeisureItem] = {}
    by_creator_title: dict[tuple[str, str], LeisureItem] = {}

    def _index_item(item: LeisureItem) -> None:
        if item.source and item.external_id:
            by_source_ext[(item.source, item.external_id)] = item
        norm_ep = _normalize_text(item.title)
        if not norm_ep:
            return
        norm_show = _normalize_text(item.show_title)
        if norm_show:
            by_show_title.setdefault((norm_show, norm_ep), item)
        elif item.creator:
            norm_creator = _normalize_text(item.creator)
            if norm_creator:
                by_creator_title.setdefault((norm_creator, norm_ep), item)

    for row in existing_rows:
        _index_item(row)

    for ep in episodes:
        ext_id = ep.external_id.strip()[:255]
        ep_title = ep.episode_title.strip()[:500]
        show_title = ep.show_title.strip()[:300]
        if not ext_id or not ep_title or not show_title:
            stats.skipped += 1
            continue

        duration = (
            ep.duration_seconds
            if (ep.duration_seconds and ep.duration_seconds > 0)
            else None
        )
        playhead = max(0, ep.playhead_seconds) if ep.playhead_seconds is not None else None

        if ep.is_completed:
            completion_pct = 100
        elif duration is not None and playhead is not None:
            completion_pct = min(100, round((playhead / duration) * 100))
        else:
            completion_pct = 0

        effective_completed = bool(ep.is_completed or completion_pct >= AUTO_COMPLETE_THRESHOLD_PCT)

        last_played_utc = _ensure_utc(ep.last_played_at) if ep.last_played_at is not None else None
        published_utc = _ensure_utc(ep.published_at) if ep.published_at is not None else None

        if respect_filters:
            lookback_days = cfg["lookback_days"]
            if lookback_days > 0:
                ref_dt = last_played_utc or published_utc
                if ref_dt is not None and ref_dt < now - timedelta(days=lookback_days):
                    stats.filtered_out += 1
                    continue

            if not effective_completed:
                played_secs = playhead or 0
                if (
                    played_secs < cfg["min_played_seconds"]
                    and completion_pct < cfg["min_played_pct"]
                ):
                    stats.filtered_out += 1
                    continue

        progress_note: str | None = None
        if not effective_completed:
            if duration is not None and playhead is not None:
                played_min = max(1, round(playhead / 60))
                total_min = max(1, round(duration / 60))
                progress_note = f"{played_min}/{total_min} min ({completion_pct}%)"
            elif playhead is not None and playhead > 0:
                played_min = max(1, round(playhead / 60))
                progress_note = f"{played_min} min ascoltati"

        safe_url = _sanitize_url(ep.url)
        safe_show_url = _sanitize_url(ep.show_url)
        safe_artwork_url = _sanitize_url(ep.artwork_url)
        estimated_minutes = (
            max(1, min(10000, round(duration / 60))) if duration is not None else None
        )
        raw_creator = ep.creator.strip() if ep.creator and ep.creator.strip() else show_title
        creator_val = raw_creator[:250]
        snippet = _clean_snippet(ep.description, max_len=600) if ep.description else None
        activity_ts = last_played_utc or now

        provider_desc = _clean_snippet(ep.description, max_len=1500) if ep.description else None
        new_meta: dict[str, Any] = {
            "provider_description": provider_desc,
            "playhead_seconds": playhead,
            "duration_seconds": duration,
            "completion_pct": completion_pct,
            "last_played_at": last_played_utc.isoformat() if last_played_utc else None,
            "published_at": published_utc.isoformat() if published_utc else None,
            "show_id": ep.show_id,
            "show_url": safe_show_url,
            "artwork_url": safe_artwork_url,
            "genres": list(ep.genres or []),
        }

        norm_key = (_normalize_text(show_title), _normalize_text(ep_title))
        existing = (
            by_source_ext.get((ep.source, ext_id))
            or by_show_title.get(norm_key)
            or by_creator_title.get(norm_key)
        )

        # Also check DB by unique key in case a non-podcast item shares (source, external_id)
        if existing is None:
            existing = db.scalar(
                select(LeisureItem).where(
                    LeisureItem.source == ep.source,
                    LeisureItem.external_id == ext_id,
                )
            )

        if existing is None:
            item = LeisureItem(
                title=ep_title,
                show_title=show_title,
                creator=creator_val,
                category=LeisureCategory.PODCAST.value,
                source=ep.source,
                external_id=ext_id,
                url=safe_url,
                estimated_minutes=estimated_minutes,
                progress_note=progress_note if not effective_completed else None,
                tags=normalize_tags(ep.genres),
                notes=snippet,
                status=(
                    LeisureStatus.COMPLETED.value
                    if effective_completed
                    else LeisureStatus.IN_PROGRESS.value
                ),
                started_at=activity_ts,
                completed_at=activity_ts if effective_completed else None,
                external_metadata=new_meta,
            )
            db.add(item)
            _index_item(item)
            stats.created += 1
            continue

        # Update existing item while strictly preserving user-authored fields
        changed = False

        if not (existing.notes or "").strip() and snippet:
            existing.notes = snippet
            changed = True

        merged_tags = _merge_tags(existing.tags, ep.genres)
        if merged_tags != list(existing.tags or []):
            existing.tags = merged_tags
            changed = True

        if not existing.show_title and show_title:
            existing.show_title = show_title
            by_show_title.setdefault(norm_key, existing)
            changed = True

        if not existing.creator and creator_val:
            existing.creator = creator_val
            changed = True

        if not existing.url and safe_url:
            existing.url = safe_url
            changed = True

        if existing.estimated_minutes is None and estimated_minutes is not None:
            existing.estimated_minutes = estimated_minutes
            changed = True

        if existing.status in _TERMINAL_STATUSES:
            if (
                existing.status == LeisureStatus.COMPLETED.value
                and existing.completed_at is None
                and effective_completed
            ):
                existing.completed_at = activity_ts
                changed = True
        elif existing.status in _PROMOTABLE_STATUSES:
            if effective_completed:
                existing.status = LeisureStatus.COMPLETED.value
                if existing.started_at is None:
                    existing.started_at = activity_ts
                existing.completed_at = activity_ts
                existing.progress_note = None
                changed = True
            else:
                if existing.status != LeisureStatus.IN_PROGRESS.value:
                    existing.status = LeisureStatus.IN_PROGRESS.value
                    changed = True
                if existing.started_at is None:
                    existing.started_at = activity_ts
                    changed = True
                existing_meta = (
                    existing.external_metadata
                    if isinstance(existing.external_metadata, dict)
                    else {}
                )
                prev_playhead = existing_meta.get("playhead_seconds")
                is_progress_regression = (
                    existing.status == LeisureStatus.IN_PROGRESS.value
                    and isinstance(prev_playhead, (int, float))
                    and playhead is not None
                    and playhead < prev_playhead
                )
                if is_progress_regression:
                    new_meta["playhead_seconds"] = prev_playhead
                    if "completion_pct" in existing_meta:
                        new_meta["completion_pct"] = existing_meta["completion_pct"]
                elif progress_note and existing.progress_note != progress_note:
                    existing.progress_note = progress_note
                    changed = True

        merged_meta = _merge_external_metadata(existing.external_metadata, new_meta)
        if merged_meta != (existing.external_metadata or {}):
            existing.external_metadata = merged_meta
            changed = True

        if changed:
            stats.updated += 1
        else:
            stats.skipped += 1

    db.commit()
    return stats
