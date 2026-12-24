import base64
import binascii
import hashlib
import secrets
from datetime import UTC, datetime
from typing import Any

from cryptography.fernet import InvalidToken
from fastapi import Request
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.core.crypto import decrypt_secret, encrypt_secret, mask_secret
from app.core.database import get_current_user_id, set_rls_user_context
from app.models.user import UserWebhookToken
from app.services.user_settings import get_user_setting, set_user_setting

LOCATION_SETTINGS_KEY = "location_settings"
LOCATION_TRACKING_STATE_KEY = "location_tracking_state"

DEFAULT_MIN_DWELL_SECONDS = 120
DEFAULT_RADIUS_METERS = 150
DEFAULT_REVISIT_COOLDOWN_MINUTES = 120


def _clamp_int(value: Any, low: int, high: int, default: int) -> int:
    try:
        num = int(value)
    except (TypeError, ValueError):
        return default
    return max(low, min(high, num))


def _load_setting_dict(db: Session, key: str) -> dict[str, Any]:
    return dict(get_user_setting(db, key) or {})


def _save_setting_dict(
    db: Session, key: str, value: dict[str, Any], *, commit: bool = True
) -> None:
    set_user_setting(db, key, value, commit=commit)


def _normalize_location_settings(raw: dict[str, Any]) -> dict[str, Any]:
    encrypted = raw.get("webhook_token_encrypted")
    return {
        "enabled": bool(raw.get("enabled", True)),
        "webhook_token_encrypted": str(encrypted) if encrypted else None,
        "min_dwell_seconds": _clamp_int(
            raw.get("min_dwell_seconds", DEFAULT_MIN_DWELL_SECONDS),
            30,
            3600,
            DEFAULT_MIN_DWELL_SECONDS,
        ),
        "default_radius_meters": _clamp_int(
            raw.get("default_radius_meters", DEFAULT_RADIUS_METERS),
            30,
            2000,
            DEFAULT_RADIUS_METERS,
        ),
        "revisit_cooldown_minutes": _clamp_int(
            raw.get("revisit_cooldown_minutes", DEFAULT_REVISIT_COOLDOWN_MINUTES),
            15,
            1440,
            DEFAULT_REVISIT_COOLDOWN_MINUTES,
        ),
    }


def get_location_settings(db: Session) -> dict[str, Any]:
    """Return normalized location tracking settings from AppSetting."""
    return _normalize_location_settings(_load_setting_dict(db, LOCATION_SETTINGS_KEY))


def update_location_settings(
    db: Session,
    *,
    enabled: bool | None = None,
    min_dwell_seconds: int | None = None,
    default_radius_meters: int | None = None,
    revisit_cooldown_minutes: int | None = None,
) -> dict[str, Any]:
    """Update and clamp location tracking settings while preserving webhook token."""
    current = get_location_settings(db)
    if enabled is not None:
        current["enabled"] = bool(enabled)
    if min_dwell_seconds is not None:
        current["min_dwell_seconds"] = _clamp_int(
            min_dwell_seconds, 30, 3600, DEFAULT_MIN_DWELL_SECONDS
        )
    if default_radius_meters is not None:
        current["default_radius_meters"] = _clamp_int(
            default_radius_meters, 30, 2000, DEFAULT_RADIUS_METERS
        )
    if revisit_cooldown_minutes is not None:
        current["revisit_cooldown_minutes"] = _clamp_int(
            revisit_cooldown_minutes, 15, 1440, DEFAULT_REVISIT_COOLDOWN_MINUTES
        )
    _save_setting_dict(db, LOCATION_SETTINGS_KEY, current, commit=True)
    return current


def get_decrypted_webhook_token(db: Session) -> str | None:
    """Decrypt and return the configured webhook token, or None if unconfigured/invalid."""
    cfg = get_location_settings(db)
    encrypted = cfg.get("webhook_token_encrypted")
    if not encrypted:
        return None
    uid = get_current_user_id(db)
    try:
        decrypted = decrypt_secret(str(encrypted), user_id=uid)
    except InvalidToken:
        return None
    return decrypted or None


def get_masked_webhook_token(db: Session) -> tuple[bool, str]:
    """Return (webhook_configured, masked_token) for API responses."""
    token = get_decrypted_webhook_token(db)
    if not token:
        return False, ""
    return True, mask_secret(token)


def rotate_webhook_token(db: Session) -> tuple[str, dict[str, Any]]:
    """Generate a fresh webhook token, store its hash + encrypted copy, and return (plaintext, settings)."""
    uid = get_current_user_id(db)
    if uid is None:
        raise RuntimeError("No active user_id bound to database session")
    plaintext = secrets.token_urlsafe(32)
    token_hash = hashlib.sha256(plaintext.encode("utf-8")).hexdigest()

    db.execute(
        delete(UserWebhookToken).where(
            UserWebhookToken.user_id == uid,
            UserWebhookToken.purpose == "owntracks",
        )
    )
    db.add(
        UserWebhookToken(
            token_hash=token_hash,
            user_id=uid,
            purpose="owntracks",
            token_prefix=mask_secret(plaintext),
            rotated_at=datetime.now(UTC),
        )
    )

    current = get_location_settings(db)
    current["webhook_token_encrypted"] = encrypt_secret(plaintext, user_id=uid)
    _save_setting_dict(db, LOCATION_SETTINGS_KEY, current, commit=True)
    return plaintext, current


def _extract_webhook_token(request: Request) -> str | None:
    auth_header = request.headers.get("Authorization", "")
    if auth_header:
        scheme, _, raw_val = auth_header.partition(" ")
        scheme_lower = scheme.lower()
        val = raw_val.strip()
        if scheme_lower == "bearer" and val:
            return val
        if scheme_lower == "basic" and val:
            try:
                decoded = base64.b64decode(val, validate=True).decode("utf-8")
            except (binascii.Error, ValueError, UnicodeDecodeError):
                return None
            if ":" in decoded:
                _, _, password = decoded.partition(":")
                return password or None
            return None

    x_token = request.headers.get("X-Webhook-Token", "").strip()
    return x_token or None


def verify_webhook_request(db: Session, request: Request) -> tuple[bool, str | None]:
    """Verify webhook availability and token across Bearer, X-Webhook-Token, or Basic Auth."""
    candidate = _extract_webhook_token(request)
    if candidate:
        token_hash = hashlib.sha256(candidate.encode("utf-8")).hexdigest()
        token_row = db.scalar(
            select(UserWebhookToken).where(
                UserWebhookToken.token_hash == token_hash,
                UserWebhookToken.purpose == "owntracks",
            )
        )
        if token_row is not None:
            set_rls_user_context(db, token_row.user_id)
            cfg = get_location_settings(db)
            if not cfg["enabled"]:
                return False, "disabled"
            return True, None

        has_any = db.scalar(
            select(UserWebhookToken.token_hash)
            .where(UserWebhookToken.purpose == "owntracks")
            .limit(1)
        )
        return (False, "invalid_token") if has_any else (False, "unconfigured")

    has_any = db.scalar(
        select(UserWebhookToken.token_hash)
        .where(UserWebhookToken.purpose == "owntracks")
        .limit(1)
    )
    if not has_any:
        return False, "unconfigured"
    return False, "missing_token"


def get_tracking_state(db: Session) -> dict[str, Any]:
    """Return ephemeral privacy-first tracking state (last_position + active_stays)."""
    raw = _load_setting_dict(db, LOCATION_TRACKING_STATE_KEY)
    last_position = raw.get("last_position")
    if not isinstance(last_position, dict):
        last_position = None
    active_stays = raw.get("active_stays")
    if not isinstance(active_stays, dict):
        active_stays = {}
    return {
        "last_position": dict(last_position) if last_position is not None else None,
        "active_stays": {
            str(k): dict(v) for k, v in active_stays.items() if isinstance(v, dict)
        },
    }


def save_tracking_state(db: Session, state: dict[str, Any], *, commit: bool = True) -> None:
    """Persist ephemeral tracking state (overwriting previous state; zero GPS history)."""
    sanitized = {
        "last_position": dict(state["last_position"]) if state.get("last_position") else None,
        "active_stays": {
            str(k): dict(v)
            for k, v in (state.get("active_stays") or {}).items()
            if isinstance(v, dict)
        },
    }
    _save_setting_dict(db, LOCATION_TRACKING_STATE_KEY, sanitized, commit=commit)
