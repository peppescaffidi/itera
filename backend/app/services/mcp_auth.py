from __future__ import annotations

import base64
import hashlib
import hmac
import json
import re
import secrets
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any
from urllib.parse import urlparse

from cryptography.fernet import InvalidToken
from fastapi import Request
from sqlalchemy import delete, func, select, update
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.crypto import _get_fernet
from app.core.database import get_current_user_id, set_rls_user_context
from app.models.mcp_auth import McpOAuthClient, McpOAuthCode, McpToken
from app.services.user_settings import get_user_setting, set_user_setting

MCP_SETTINGS_KEY = "mcp_settings"
ACCESS_TOKEN_TTL_SECONDS = 3600
REFRESH_TOKEN_TTL_DAYS = 30
AUTH_CODE_TTL_SECONDS = 300
CONSENT_TOKEN_TTL_SECONDS = 600
MAX_REGISTERED_OAUTH_CLIENTS = 50
STALE_CLIENT_PRUNE_HOURS = 24

_PKCE_VERIFIER_RE = re.compile(r"^[A-Za-z0-9._~-]{43,128}$")
_SAFE_NETLOC_RE = re.compile(r"^[A-Za-z0-9.\[\]:-]+$")


class McpAuthError(Exception):
    """Domain error for OAuth 2.1 / MCP auth operations."""

    def __init__(self, error: str, description: str, status_code: int = 400) -> None:
        super().__init__(description)
        self.error = error
        self.description = description
        self.status_code = status_code


@dataclass(frozen=True)
class McpPrincipal:
    """Resolved authenticated caller identity for an MCP request."""

    user_id: uuid.UUID
    user_email: str
    scope: str
    token_type: str
    client_name: str
    read_only_global: bool
    token_id: uuid.UUID | None = None

    @property
    def can_write(self) -> bool:
        if self.read_only_global:
            return False
        scopes = set(self.scope.split())
        return "write" in scopes


def _utcnow() -> datetime:
    return datetime.now(UTC)


def _ensure_utc(dt: datetime | None) -> datetime | None:
    if dt is None:
        return None
    if dt.tzinfo is None:
        return dt.replace(tzinfo=UTC)
    return dt.astimezone(UTC)


def hash_secret(raw: str) -> str:
    """Return hex SHA-256 hash of a token or secret."""
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def verify_pkce_s256(code_verifier: str, code_challenge: str) -> bool:
    """Verify OAuth 2.1 PKCE S256 challenge against RFC 7636 verifier."""
    if not code_verifier or not code_challenge or not _PKCE_VERIFIER_RE.match(code_verifier):
        return False
    digest = hashlib.sha256(code_verifier.encode("ascii")).digest()
    computed = base64.urlsafe_b64encode(digest).rstrip(b"=").decode("ascii")
    return hmac.compare_digest(computed, code_challenge)


def resolve_public_base_url(request: Request) -> str:
    """Resolve the public HTTPS base URL for OAuth discovery and issuer URLs safely."""
    configured = settings.public_backend_url.strip().rstrip("/")
    if configured:
        return configured

    raw_proto = request.headers.get("x-forwarded-proto", "").split(",")[0].strip().lower()
    proto = (
        raw_proto
        if raw_proto in {"http", "https"}
        else (request.url.scheme if request.url.scheme in {"http", "https"} else "https")
    )
    # Prefer request.url.netloc (validated Host header on Cloud Run) over spoofable X-Forwarded-Host
    netloc = (request.url.netloc or "").strip()
    if netloc and _SAFE_NETLOC_RE.match(netloc):
        return f"{proto}://{netloc}".rstrip("/")
    return str(request.base_url).rstrip("/")


def normalize_oauth_scope(raw_scope: str | None) -> str:
    """Normalize OAuth scope string into Itera's 'read' or 'read write'."""
    if not raw_scope or not raw_scope.strip():
        return "read write"
    tokens = {tok.strip().lower() for tok in raw_scope.split() if tok.strip()}
    if tokens == {"read"}:
        return "read"
    if "write" in tokens:
        return "read write"
    # External MCP clients may pass custom/vendor scopes (e.g. 'claudeai', 'mcp:tools').
    # Grant standard 'read write' unless caller explicitly requested read-only.
    return "read write"


def validate_redirect_uri(uri: str) -> str:
    """Validate an OAuth 2.1 redirect URI (HTTPS or localhost loopback HTTP)."""
    cleaned = uri.strip()
    if not cleaned:
        raise McpAuthError("invalid_redirect_uri", "Redirect URI cannot be empty")
    parsed = urlparse(cleaned)
    if parsed.fragment:
        raise McpAuthError("invalid_redirect_uri", "Redirect URI must not contain a fragment")
    if parsed.username is not None or parsed.password is not None:
        raise McpAuthError("invalid_redirect_uri", "Redirect URI must not contain credentials")
    if not parsed.hostname:
        raise McpAuthError("invalid_redirect_uri", "Redirect URI must include a valid hostname")
    if parsed.scheme == "https":
        return cleaned
    if parsed.scheme == "http" and parsed.hostname in {"localhost", "127.0.0.1", "::1"}:
        return cleaned
    raise McpAuthError(
        "invalid_redirect_uri",
        "Redirect URI must use https:// or http://localhost / http://127.0.0.1",
    )


def get_mcp_settings(db: Session, *, user_id: uuid.UUID | None = None) -> dict[str, bool]:
    """Return per-user MCP enabled and read_only settings."""
    raw = get_user_setting(db, MCP_SETTINGS_KEY, user_id=user_id) or {}
    return {
        "enabled": bool(raw.get("enabled", True)),
        "read_only": bool(raw.get("read_only", False)),
    }


def update_mcp_settings(
    db: Session,
    *,
    enabled: bool | None = None,
    read_only: bool | None = None,
    user_id: uuid.UUID | None = None,
) -> dict[str, bool]:
    """Update per-user MCP settings in AppSetting."""
    current = get_mcp_settings(db, user_id=user_id)
    if enabled is not None:
        current["enabled"] = enabled
    if read_only is not None:
        current["read_only"] = read_only
    set_user_setting(db, MCP_SETTINGS_KEY, current, user_id=user_id, commit=True)
    return current


def register_oauth_client(
    db: Session,
    *,
    client_name: str,
    redirect_uris: list[str],
    grant_types: list[str] | None = None,
    token_endpoint_auth_method: str = "none",
) -> tuple[McpOAuthClient, str | None]:
    """Register a dynamic OAuth 2.1 client (RFC 7591) with stale-client pruning and cap."""
    # Prune stale unauthorized clients older than 24h to prevent DB bloat
    cutoff = _utcnow() - timedelta(hours=STALE_CLIENT_PRUNE_HOURS)
    used_client_ids = select(McpToken.client_id).where(McpToken.client_id.is_not(None)).distinct()
    db.execute(
        delete(McpOAuthClient).where(
            McpOAuthClient.created_at < cutoff,
            McpOAuthClient.client_id.not_in(used_client_ids),
        )
    )
    active_count = (
        db.scalar(select(func.count(McpOAuthClient.id)).where(McpOAuthClient.revoked_at.is_(None)))
        or 0
    )
    if active_count >= MAX_REGISTERED_OAUTH_CLIENTS:
        raise McpAuthError(
            "invalid_client_metadata",
            "Maximum number of registered OAuth clients reached; revoke unused clients in Settings",
            status_code=429,
        )

    validated_uris = [validate_redirect_uri(u) for u in redirect_uris]
    auth_method = (
        token_endpoint_auth_method
        if token_endpoint_auth_method in {"none", "client_secret_post", "client_secret_basic"}
        else "none"
    )
    allowed_grants = {"authorization_code", "refresh_token"}
    effective_grants = [
        g for g in (grant_types or ["authorization_code", "refresh_token"]) if g in allowed_grants
    ]
    if "authorization_code" not in effective_grants:
        effective_grants.insert(0, "authorization_code")

    client_id = f"itera_cli_{secrets.token_hex(16)}"
    plain_secret: str | None = None
    secret_hash: str | None = None
    if auth_method in {"client_secret_post", "client_secret_basic"}:
        plain_secret = f"itera_sec_{secrets.token_urlsafe(32)}"
        secret_hash = hash_secret(plain_secret)

    client = McpOAuthClient(
        client_id=client_id,
        client_secret_hash=secret_hash,
        client_name=client_name.strip()[:200] or "MCP Client",
        redirect_uris=validated_uris,
        grant_types=effective_grants,
        token_endpoint_auth_method=auth_method,
    )
    db.add(client)
    db.commit()
    db.refresh(client)
    return client, plain_secret


def sign_consent_payload(payload: dict[str, Any]) -> str:
    """Create a Fernet-signed consent token carrying validated OAuth authorize params."""
    raw = json.dumps(payload, separators=(",", ":")).encode("utf-8")
    return _get_fernet().encrypt(raw).decode("utf-8")


def verify_consent_payload(consent_token: str) -> dict[str, Any]:
    """Decrypt and validate a signed consent token within TTL."""
    if not consent_token:
        raise McpAuthError("invalid_request", "Missing consent token")
    try:
        raw = _get_fernet().decrypt(consent_token.encode("utf-8"), ttl=CONSENT_TOKEN_TTL_SECONDS)
        data = json.loads(raw.decode("utf-8"))
        if not isinstance(data, dict):
            raise McpAuthError("invalid_request", "Malformed consent token")
        return data
    except InvalidToken as exc:
        raise McpAuthError(
            "invalid_request", "Consent request expired or invalid; please restart sign-in"
        ) from exc


def issue_authorization_code(
    db: Session,
    *,
    client_id: str,
    redirect_uri: str,
    scope: str,
    resource: str | None,
    code_challenge: str,
    code_challenge_method: str,
    user_email: str,
    user_id: uuid.UUID | None = None,
) -> str:
    """Create a short-lived single-use OAuth 2.1 authorization code."""
    uid = user_id or get_current_user_id(db)
    if uid is None:
        raise RuntimeError("No active user_id bound to database session")
    raw_code = f"itera_code_{secrets.token_urlsafe(32)}"
    code_row = McpOAuthCode(
        code_hash=hash_secret(raw_code),
        client_id=client_id,
        redirect_uri=redirect_uri,
        scope=scope,
        resource=resource,
        code_challenge=code_challenge,
        code_challenge_method=code_challenge_method,
        user_id=uid,
        user_email=user_email,
        expires_at=_utcnow() + timedelta(seconds=AUTH_CODE_TTL_SECONDS),
    )
    db.add(code_row)
    db.commit()
    return raw_code


def _verify_client_auth(db: Session, client_id: str, client_secret: str | None) -> McpOAuthClient:
    client = db.scalar(
        select(McpOAuthClient).where(
            McpOAuthClient.client_id == client_id,
            McpOAuthClient.revoked_at.is_(None),
        )
    )
    if client is None:
        raise McpAuthError("invalid_client", "Unknown or revoked OAuth client", status_code=401)
    if client.token_endpoint_auth_method in {"client_secret_post", "client_secret_basic"}:
        if not client_secret or not client.client_secret_hash:
            raise McpAuthError("invalid_client", "Missing client secret", status_code=401)
        if not hmac.compare_digest(hash_secret(client_secret), client.client_secret_hash):
            raise McpAuthError("invalid_client", "Invalid client secret", status_code=401)
    return client


def _mint_oauth_token_pair(
    db: Session,
    *,
    client: McpOAuthClient,
    scope: str,
    resource: str | None,
    user_email: str,
    user_id: uuid.UUID,
) -> dict[str, Any]:
    now = _utcnow()
    raw_access = f"itera_at_{secrets.token_urlsafe(36)}"
    raw_refresh = f"itera_rt_{secrets.token_urlsafe(36)}"

    access_row = McpToken(
        token_hash=hash_secret(raw_access),
        token_prefix=raw_access[:14],
        token_type="oauth_access",
        name=client.client_name,
        client_id=client.client_id,
        scope=scope,
        resource=resource,
        user_id=user_id,
        user_email=user_email,
        expires_at=now + timedelta(seconds=ACCESS_TOKEN_TTL_SECONDS),
    )
    refresh_row = McpToken(
        token_hash=hash_secret(raw_refresh),
        token_prefix=raw_refresh[:14],
        token_type="oauth_refresh",
        name=client.client_name,
        client_id=client.client_id,
        scope=scope,
        resource=resource,
        user_id=user_id,
        user_email=user_email,
        expires_at=now + timedelta(days=REFRESH_TOKEN_TTL_DAYS),
    )
    db.add(access_row)
    db.add(refresh_row)
    db.commit()

    return {
        "access_token": raw_access,
        "token_type": "Bearer",
        "expires_in": ACCESS_TOKEN_TTL_SECONDS,
        "refresh_token": raw_refresh,
        "scope": scope,
    }


def exchange_authorization_code(
    db: Session,
    *,
    code: str,
    redirect_uri: str,
    client_id: str,
    code_verifier: str,
    client_secret: str | None = None,
) -> dict[str, Any]:
    """Exchange a single-use authorization code + PKCE verifier for access + refresh tokens."""
    client = _verify_client_auth(db, client_id, client_secret)
    code_hash = hash_secret(code)
    code_row = db.scalar(
        select(McpOAuthCode)
        .where(McpOAuthCode.code_hash == code_hash)
        .execution_options(skip_tenant_filter=True)
    )
    if code_row is None or code_row.client_id != client.client_id:
        raise McpAuthError("invalid_grant", "Invalid authorization code")

    set_rls_user_context(db, code_row.user_id)
    if not get_mcp_settings(db, user_id=code_row.user_id)["enabled"]:
        raise McpAuthError("access_denied", "MCP server is currently disabled", status_code=403)

    now = _utcnow()
    if code_row.used_at is not None:
        raise McpAuthError("invalid_grant", "Authorization code has already been used")
    expires_at = _ensure_utc(code_row.expires_at)
    if expires_at is None or expires_at <= now:
        raise McpAuthError("invalid_grant", "Authorization code has expired")
    if code_row.redirect_uri != redirect_uri:
        raise McpAuthError("invalid_grant", "Redirect URI mismatch")
    if code_row.code_challenge_method != "S256" or not verify_pkce_s256(
        code_verifier, code_row.code_challenge
    ):
        raise McpAuthError("invalid_grant", "PKCE code_verifier verification failed")

    # Atomic single-use claim to prevent concurrent double-redemption
    claim = db.execute(
        update(McpOAuthCode)
        .where(McpOAuthCode.code_hash == code_hash, McpOAuthCode.used_at.is_(None))
        .values(used_at=now)
    )
    if claim.rowcount != 1:
        db.rollback()
        raise McpAuthError("invalid_grant", "Authorization code has already been used")

    return _mint_oauth_token_pair(
        db,
        client=client,
        scope=code_row.scope,
        resource=code_row.resource,
        user_email=code_row.user_email,
        user_id=code_row.user_id,
    )


def refresh_oauth_tokens(
    db: Session,
    *,
    refresh_token: str,
    client_id: str,
    client_secret: str | None = None,
) -> dict[str, Any]:
    """Atomically rotate a valid refresh token into a fresh access + refresh token pair."""
    client = _verify_client_auth(db, client_id, client_secret)
    token_row = db.scalar(
        select(McpToken)
        .where(
            McpToken.token_hash == hash_secret(refresh_token),
            McpToken.token_type == "oauth_refresh",
            McpToken.client_id == client.client_id,
        )
        .execution_options(skip_tenant_filter=True)
    )
    now = _utcnow()
    if token_row is None or token_row.revoked_at is not None:
        raise McpAuthError("invalid_grant", "Invalid or revoked refresh token")
    set_rls_user_context(db, token_row.user_id)
    if not get_mcp_settings(db, user_id=token_row.user_id)["enabled"]:
        raise McpAuthError("access_denied", "MCP server is currently disabled", status_code=403)
    expires_at = _ensure_utc(token_row.expires_at)
    if expires_at is not None and expires_at <= now:
        raise McpAuthError("invalid_grant", "Refresh token has expired")

    claim = db.execute(
        update(McpToken)
        .where(McpToken.id == token_row.id, McpToken.revoked_at.is_(None))
        .values(revoked_at=now)
    )
    if claim.rowcount != 1:
        db.rollback()
        raise McpAuthError("invalid_grant", "Refresh token has already been rotated or revoked")

    return _mint_oauth_token_pair(
        db,
        client=client,
        scope=token_row.scope,
        resource=token_row.resource,
        user_email=token_row.user_email,
        user_id=token_row.user_id,
    )


def revoke_raw_token(
    db: Session,
    raw_token: str,
    *,
    client_id: str | None = None,
    client_secret: str | None = None,
) -> None:
    """Revoke an OAuth access/refresh token (RFC 7009); never revokes PATs."""
    if not raw_token:
        return
    token_row = db.scalar(
        select(McpToken)
        .where(
            McpToken.token_hash == hash_secret(raw_token),
            McpToken.token_type.in_(["oauth_access", "oauth_refresh"]),
        )
        .execution_options(skip_tenant_filter=True)
    )
    if token_row is None or token_row.revoked_at is not None:
        return
    set_rls_user_context(db, token_row.user_id)

    if token_row.client_id is not None:
        if client_id and client_id != token_row.client_id:
            raise McpAuthError("invalid_client", "Token does not belong to client", status_code=401)
        client = db.scalar(
            select(McpOAuthClient).where(McpOAuthClient.client_id == token_row.client_id)
        )
        if client is not None and client.token_endpoint_auth_method in {
            "client_secret_post",
            "client_secret_basic",
        }:
            _verify_client_auth(db, client.client_id, client_secret)

    now = _utcnow()
    token_row.revoked_at = now
    # Revoking a refresh token also revokes active access tokens issued to that client
    if token_row.token_type == "oauth_refresh" and token_row.client_id is not None:
        db.execute(
            update(McpToken)
            .where(
                McpToken.client_id == token_row.client_id,
                McpToken.token_type == "oauth_access",
                McpToken.revoked_at.is_(None),
            )
            .values(revoked_at=now)
        )
    db.commit()


def create_personal_access_token(
    db: Session,
    *,
    name: str,
    scope: str,
    user_email: str,
    user_id: uuid.UUID | None = None,
) -> tuple[str, McpToken]:
    """Create a revocable Personal Access Token for Desktop/CLI MCP clients."""
    uid = user_id or get_current_user_id(db)
    if uid is None:
        raise RuntimeError("No active user_id bound to database session")
    raw_token = f"itera_pat_{secrets.token_urlsafe(36)}"
    row = McpToken(
        token_hash=hash_secret(raw_token),
        token_prefix=raw_token[:14],
        token_type="pat",
        name=name.strip(),
        client_id=None,
        scope=scope,
        resource=None,
        user_id=uid,
        user_email=user_email,
        expires_at=None,
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return raw_token, row


def authenticate_mcp_bearer(db: Session, raw_token: str) -> McpPrincipal | None:
    """Validate an MCP Bearer token (OAuth access token or PAT) and return principal."""
    if not raw_token:
        return None

    token_row = db.scalar(
        select(McpToken)
        .where(
            McpToken.token_hash == hash_secret(raw_token),
            McpToken.token_type.in_(["oauth_access", "pat"]),
            McpToken.revoked_at.is_(None),
        )
        .execution_options(skip_tenant_filter=True)
    )
    if token_row is None:
        return None

    set_rls_user_context(db, token_row.user_id)
    cfg = get_mcp_settings(db, user_id=token_row.user_id)
    if not cfg["enabled"]:
        return None

    now = _utcnow()
    expires_at = _ensure_utc(token_row.expires_at)
    if expires_at is not None and expires_at <= now:
        return None

    if token_row.client_id is not None:
        client = db.scalar(
            select(McpOAuthClient).where(McpOAuthClient.client_id == token_row.client_id)
        )
        if client is None or client.revoked_at is not None:
            return None

    token_row.last_used_at = now
    db.commit()

    return McpPrincipal(
        user_id=token_row.user_id,
        user_email=token_row.user_email,
        scope=token_row.scope,
        token_type=token_row.token_type,
        client_name=token_row.name,
        read_only_global=cfg["read_only"],
        token_id=token_row.id,
    )
