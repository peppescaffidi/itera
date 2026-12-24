from __future__ import annotations

import uuid
from datetime import UTC, datetime
from urllib.parse import urlencode, urlparse

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.auth import require_allowed_user
from app.core.database import get_db
from app.models.mcp_auth import McpOAuthClient, McpToken
from app.schemas.mcp import (
    McpOAuthClientOut,
    McpSettingsOut,
    McpSettingsUpdate,
    McpTokenCreate,
    McpTokenCreateOut,
    McpTokenOut,
    OAuthConsentDecisionIn,
    OAuthConsentDecisionOut,
    OAuthConsentInfoOut,
)
from app.services.mcp_auth import (
    McpAuthError,
    create_personal_access_token,
    get_mcp_settings,
    issue_authorization_code,
    resolve_public_base_url,
    update_mcp_settings,
    verify_consent_payload,
)

router = APIRouter(prefix="/mcp", tags=["mcp-settings"])


def _to_token_out(row: McpToken) -> McpTokenOut:
    return McpTokenOut(
        id=row.id,
        name=row.name,
        token_prefix=row.token_prefix,
        token_type=row.token_type,
        scope=row.scope,
        client_id=row.client_id,
        last_used_at=row.last_used_at,
        expires_at=row.expires_at,
        created_at=row.created_at,
    )


def _build_mcp_settings_out(db: Session, request: Request) -> McpSettingsOut:
    cfg = get_mcp_settings(db)
    base_url = resolve_public_base_url(request)
    now = datetime.now(UTC)

    pats = db.scalars(
        select(McpToken)
        .where(McpToken.token_type == "pat", McpToken.revoked_at.is_(None))
        .order_by(McpToken.created_at.desc())
    ).all()

    clients = db.scalars(
        select(McpOAuthClient)
        .where(McpOAuthClient.revoked_at.is_(None))
        .order_by(McpOAuthClient.created_at.desc())
    ).all()

    oauth_tokens = db.scalars(
        select(McpToken).where(
            McpToken.token_type.in_(["oauth_access", "oauth_refresh"]),
            McpToken.revoked_at.is_(None),
        )
    ).all()

    client_stats: dict[str, tuple[int, datetime | None]] = {}
    for tok in oauth_tokens:
        if not tok.client_id:
            continue
        exp = tok.expires_at
        if exp is not None:
            exp_utc = exp.replace(tzinfo=UTC) if exp.tzinfo is None else exp.astimezone(UTC)
            if exp_utc <= now:
                continue
        count, last_used = client_stats.get(tok.client_id, (0, None))
        tok_last = tok.last_used_at
        if tok_last is not None:
            tok_last = (
                tok_last.replace(tzinfo=UTC)
                if tok_last.tzinfo is None
                else tok_last.astimezone(UTC)
            )
            if last_used is None or tok_last > last_used:
                last_used = tok_last
        client_stats[tok.client_id] = (count + 1, last_used)

    oauth_clients_out: list[McpOAuthClientOut] = []
    for cl in clients:
        active_count, last_used = client_stats.get(cl.client_id, (0, None))
        # Only display clients that have actually been authorized (have active tokens or usage)
        if active_count == 0 and last_used is None:
            continue
        oauth_clients_out.append(
            McpOAuthClientOut(
                client_id=cl.client_id,
                client_name=cl.client_name,
                redirect_uris=list(cl.redirect_uris or []),
                active_tokens_count=active_count,
                last_used_at=last_used,
                created_at=cl.created_at,
            )
        )

    return McpSettingsOut(
        mcp_url=f"{base_url}/mcp",
        enabled=cfg["enabled"],
        read_only=cfg["read_only"],
        personal_tokens=[_to_token_out(p) for p in pats],
        oauth_clients=oauth_clients_out,
    )


@router.get("/settings", response_model=McpSettingsOut)
def get_mcp_settings_endpoint(request: Request, db: Session = Depends(get_db)) -> McpSettingsOut:
    """Return MCP server configuration, endpoint URL, PATs, and OAuth clients."""
    return _build_mcp_settings_out(db, request)


@router.put("/settings", response_model=McpSettingsOut)
def update_mcp_settings_endpoint(
    payload: McpSettingsUpdate,
    request: Request,
    db: Session = Depends(get_db),
) -> McpSettingsOut:
    """Update global MCP enabled / read_only flags."""
    update_mcp_settings(db, enabled=payload.enabled, read_only=payload.read_only)
    return _build_mcp_settings_out(db, request)


@router.post("/tokens", response_model=McpTokenCreateOut, status_code=status.HTTP_201_CREATED)
def create_mcp_pat_endpoint(
    payload: McpTokenCreate,
    user_email: str = Depends(require_allowed_user),
    db: Session = Depends(get_db),
) -> McpTokenCreateOut:
    """Generate a new revocable Personal Access Token (returned once in plaintext)."""
    raw_token, row = create_personal_access_token(
        db, name=payload.name, scope=payload.scope, user_email=user_email
    )
    return McpTokenCreateOut(token=raw_token, item=_to_token_out(row))


@router.delete("/tokens/{token_id}", status_code=status.HTTP_204_NO_CONTENT)
def revoke_mcp_token_endpoint(token_id: uuid.UUID, db: Session = Depends(get_db)) -> None:
    """Revoke a Personal Access Token or individual OAuth token."""
    row = db.get(McpToken, token_id)
    if row is None or row.revoked_at is not None:
        raise HTTPException(status_code=404, detail="MCP token not found")
    row.revoked_at = datetime.now(UTC)
    db.commit()


@router.delete("/clients/{client_id}", status_code=status.HTTP_204_NO_CONTENT)
def revoke_mcp_oauth_client_endpoint(client_id: str, db: Session = Depends(get_db)) -> None:
    """Revoke an OAuth client and all of its active access/refresh tokens."""
    client = db.scalar(
        select(McpOAuthClient).where(
            McpOAuthClient.client_id == client_id,
            McpOAuthClient.revoked_at.is_(None),
        )
    )
    if client is None:
        raise HTTPException(status_code=404, detail="MCP OAuth client not found")

    now = datetime.now(UTC)
    client.revoked_at = now
    tokens = db.scalars(
        select(McpToken).where(
            McpToken.client_id == client_id,
            McpToken.revoked_at.is_(None),
        )
    ).all()
    for tok in tokens:
        tok.revoked_at = now
    db.commit()


@router.get("/oauth/consent-info", response_model=OAuthConsentInfoOut)
def get_oauth_consent_info(
    consent_token: str = Query(..., min_length=1),
    db: Session = Depends(get_db),
) -> OAuthConsentInfoOut:
    """Inspect a signed consent_token for the frontend OAuth approval screen."""
    try:
        data = verify_consent_payload(consent_token)
    except McpAuthError as exc:
        raise HTTPException(status_code=400, detail=exc.description) from exc

    client_id = str(data.get("client_id") or "")
    client = db.scalar(
        select(McpOAuthClient).where(
            McpOAuthClient.client_id == client_id,
            McpOAuthClient.revoked_at.is_(None),
        )
    )
    if client is None:
        raise HTTPException(status_code=400, detail="OAuth client is no longer active")

    redirect_uri = str(data.get("redirect_uri") or "")
    redirect_host = urlparse(redirect_uri).netloc or redirect_uri
    cfg = get_mcp_settings(db)
    return OAuthConsentInfoOut(
        client_id=client.client_id,
        client_name=client.client_name,
        redirect_host=redirect_host,
        scope=str(data.get("scope") or "read write"),
        read_only_mode=cfg["read_only"],
        mcp_enabled=cfg["enabled"],
    )


@router.post("/oauth/approve", response_model=OAuthConsentDecisionOut)
def approve_oauth_consent(
    payload: OAuthConsentDecisionIn,
    user_email: str = Depends(require_allowed_user),
    db: Session = Depends(get_db),
) -> OAuthConsentDecisionOut:
    """User approved OAuth consent in Itera UI; issue authorization_code and return redirect URL."""
    if not get_mcp_settings(db)["enabled"]:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="MCP server is currently disabled",
        )
    try:
        data = verify_consent_payload(payload.consent_token)
    except McpAuthError as exc:
        raise HTTPException(status_code=400, detail=exc.description) from exc

    client_id = str(data.get("client_id") or "")
    redirect_uri = str(data.get("redirect_uri") or "")
    client = db.scalar(
        select(McpOAuthClient).where(
            McpOAuthClient.client_id == client_id,
            McpOAuthClient.revoked_at.is_(None),
        )
    )
    if client is None or redirect_uri not in (client.redirect_uris or []):
        raise HTTPException(status_code=400, detail="Invalid OAuth client or redirect_uri")

    effective_scope = payload.scope or str(data.get("scope") or "read write")
    code = issue_authorization_code(
        db,
        client_id=client.client_id,
        redirect_uri=redirect_uri,
        scope=effective_scope,
        resource=data.get("resource"),
        code_challenge=str(data.get("code_challenge") or ""),
        code_challenge_method=str(data.get("code_challenge_method") or "S256"),
        user_email=user_email,
    )

    params: dict[str, str] = {"code": code}
    state = str(data.get("state") or "")
    if state:
        params["state"] = state
    sep = "&" if "?" in redirect_uri else "?"
    return OAuthConsentDecisionOut(redirect_url=f"{redirect_uri}{sep}{urlencode(params)}")


@router.post("/oauth/deny", response_model=OAuthConsentDecisionOut)
def deny_oauth_consent(
    payload: OAuthConsentDecisionIn,
    db: Session = Depends(get_db),
) -> OAuthConsentDecisionOut:
    """User denied OAuth consent; validate client/redirect and return error redirect URL."""
    try:
        data = verify_consent_payload(payload.consent_token)
    except McpAuthError as exc:
        raise HTTPException(status_code=400, detail=exc.description) from exc

    client_id = str(data.get("client_id") or "")
    redirect_uri = str(data.get("redirect_uri") or "")
    client = db.scalar(
        select(McpOAuthClient).where(
            McpOAuthClient.client_id == client_id,
            McpOAuthClient.revoked_at.is_(None),
        )
    )
    if client is None or redirect_uri not in (client.redirect_uris or []):
        raise HTTPException(status_code=400, detail="Invalid OAuth client or redirect_uri")

    params: dict[str, str] = {
        "error": "access_denied",
        "error_description": "User denied authorization",
    }
    state = str(data.get("state") or "")
    if state:
        params["state"] = state
    sep = "&" if "?" in redirect_uri else "?"
    return OAuthConsentDecisionOut(redirect_url=f"{redirect_uri}{sep}{urlencode(params)}")
