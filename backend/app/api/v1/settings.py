import time
from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.crypto import decrypt_secret, encrypt_secret, mask_secret
from app.core.database import get_current_user_id, get_db
from app.providers.base import AIProviderError
from app.providers.factory import create_llm_provider
from app.providers.openai_compat import PROVIDER_DEFAULT_BASE_URLS
from app.schemas.settings_ai import AISettingsOut, AISettingsUpdate, AITestOut, AITestRequest
from app.services.user_settings import get_user_setting, set_user_setting

router = APIRouter(prefix="/settings", tags=["settings"])

AI_SETTINGS_KEY = "ai_settings"


def _load_stored_ai_dict(db: Session) -> dict[str, Any]:
    return dict(get_user_setting(db, AI_SETTINGS_KEY) or {})


def get_effective_ai_config(db: Session) -> dict[str, Any]:
    """Return effective AI configuration (DB overrides + env fallbacks) with decrypted API key."""
    stored = _load_stored_ai_dict(db)
    provider = str(stored.get("provider") or settings.ai_provider or "ollama")
    model = str(stored.get("model") or settings.ai_model or "llama3.2")
    default_url = PROVIDER_DEFAULT_BASE_URLS.get(provider, settings.ai_base_url)
    base_url = str(stored.get("base_url") if "base_url" in stored else default_url or "")

    encrypted_key = stored.get("encrypted_api_key")
    uid = get_current_user_id(db)
    if encrypted_key:
        try:
            api_key = decrypt_secret(str(encrypted_key), user_id=uid)
        except Exception:
            api_key = ""
    elif "encrypted_api_key" in stored:
        # Explicitly cleared
        api_key = ""
    else:
        api_key = settings.ai_api_key or ""

    return {
        "provider": provider,
        "model": model,
        "base_url": base_url,
        "api_key": api_key,
        "temperature": float(stored.get("temperature", 0.3)),
        "timezone": str(stored.get("timezone") or settings.app_timezone),
        "work_start_hour": int(stored.get("work_start_hour", 8)),
        "work_end_hour": int(stored.get("work_end_hour", 20)),
    }


def _to_settings_out(cfg: dict[str, Any]) -> AISettingsOut:
    raw_key = cfg.get("api_key", "")
    return AISettingsOut(
        provider=cfg["provider"],
        model=cfg["model"],
        base_url=cfg["base_url"],
        has_api_key=bool(raw_key),
        api_key_masked=mask_secret(raw_key),
        temperature=cfg["temperature"],
        timezone=cfg["timezone"],
        work_start_hour=cfg["work_start_hour"],
        work_end_hour=cfg["work_end_hour"],
    )


@router.get("/ai", response_model=AISettingsOut)
def get_ai_settings(db: Session = Depends(get_db)) -> AISettingsOut:
    """Return current AI provider settings with masked API key."""
    return _to_settings_out(get_effective_ai_config(db))


@router.put("/ai", response_model=AISettingsOut)
def update_ai_settings(payload: AISettingsUpdate, db: Session = Depends(get_db)) -> AISettingsOut:
    """Update AI provider settings without overwriting existing API key unless specified."""
    if payload.work_end_hour <= payload.work_start_hour:
        raise HTTPException(
            status_code=422, detail="work_end_hour must be greater than work_start_hour"
        )

    stored = _load_stored_ai_dict(db)
    provider = payload.provider.strip().lower()
    default_url = PROVIDER_DEFAULT_BASE_URLS.get(provider, "")
    base_url = (payload.base_url if payload.base_url is not None else default_url).strip()

    new_val: dict[str, Any] = {
        "provider": provider,
        "model": payload.model.strip(),
        "base_url": base_url,
        "temperature": payload.temperature,
        "timezone": payload.timezone.strip(),
        "work_start_hour": payload.work_start_hour,
        "work_end_hour": payload.work_end_hour,
    }

    uid = get_current_user_id(db)
    if payload.clear_api_key:
        new_val["encrypted_api_key"] = ""
    elif payload.api_key is not None and payload.api_key.strip():
        new_val["encrypted_api_key"] = encrypt_secret(payload.api_key.strip(), user_id=uid)
    elif "encrypted_api_key" in stored:
        new_val["encrypted_api_key"] = stored["encrypted_api_key"]

    set_user_setting(db, AI_SETTINGS_KEY, new_val, commit=True)

    return _to_settings_out(get_effective_ai_config(db))


@router.post("/ai/test", response_model=AITestOut)
async def test_ai_settings(
    payload: AITestRequest | None = None, db: Session = Depends(get_db)
) -> AITestOut:
    """Test connectivity to the configured (or unsaved override) AI provider."""
    cfg = get_effective_ai_config(db)
    provider_name = (
        payload.provider.strip().lower() if payload and payload.provider else cfg["provider"]
    )
    model_name = payload.model.strip() if payload and payload.model else cfg["model"]
    base_url = (
        payload.base_url.strip()
        if payload and payload.base_url is not None
        else (
            PROVIDER_DEFAULT_BASE_URLS.get(provider_name, cfg["base_url"])
            if provider_name != cfg["provider"]
            else cfg["base_url"]
        )
    )
    api_key = (
        payload.api_key.strip()
        if payload and payload.api_key and payload.api_key.strip()
        else cfg["api_key"]
    )

    started = time.perf_counter()
    try:
        llm = create_llm_provider(
            provider=provider_name,
            model=model_name,
            base_url=base_url,
            api_key=api_key,
        )
        ok, message = await llm.healthcheck()
    except AIProviderError as exc:
        ok, message = False, str(exc)

    latency_ms = int((time.perf_counter() - started) * 1000)
    return AITestOut(
        ok=ok,
        provider=provider_name,
        model=model_name,
        message=message,
        latency_ms=latency_ms,
    )
