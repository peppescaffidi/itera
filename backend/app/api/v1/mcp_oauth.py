from __future__ import annotations

import base64
import json
from typing import Any
from urllib.parse import quote, unquote, urlencode

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from fastapi.responses import JSONResponse, RedirectResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.database import get_db
from app.models.mcp_auth import McpOAuthClient
from app.schemas.mcp import OAuthRegisterRequest, OAuthRegisterResponse
from app.services.mcp_auth import (
    McpAuthError,
    exchange_authorization_code,
    get_mcp_settings,
    normalize_oauth_scope,
    refresh_oauth_tokens,
    register_oauth_client,
    resolve_public_base_url,
    revoke_raw_token,
    sign_consent_payload,
)

oauth_router = APIRouter(tags=["mcp-oauth"])


def _oauth_error_json(error: str, description: str, status_code: int = 400) -> JSONResponse:
    return JSONResponse(
        status_code=status_code,
        content={"error": error, "error_description": description},
        headers={"Cache-Control": "no-store", "Pragma": "no-cache"},
    )


def _protected_resource_metadata(request: Request) -> dict[str, Any]:
    base = resolve_public_base_url(request)
    return {
        "resource": f"{base}/mcp",
        "authorization_servers": [base],
        "bearer_methods_supported": ["header"],
        "scopes_supported": ["read", "write"],
    }


@oauth_router.get("/.well-known/oauth-protected-resource")
def oauth_protected_resource_root(request: Request) -> dict[str, Any]:
    """RFC 9728 OAuth 2.0 Protected Resource Metadata (root)."""
    return _protected_resource_metadata(request)


@oauth_router.get("/.well-known/oauth-protected-resource/mcp")
def oauth_protected_resource_mcp(request: Request) -> dict[str, Any]:
    """RFC 9728 OAuth 2.0 Protected Resource Metadata (/mcp path)."""
    return _protected_resource_metadata(request)


@oauth_router.get("/.well-known/oauth-authorization-server")
def oauth_authorization_server_metadata(request: Request) -> dict[str, Any]:
    """RFC 8414 OAuth 2.0 Authorization Server Metadata."""
    base = resolve_public_base_url(request)
    return {
        "issuer": base,
        "authorization_endpoint": f"{base}/oauth/authorize",
        "token_endpoint": f"{base}/oauth/token",
        "registration_endpoint": f"{base}/oauth/register",
        "revocation_endpoint": f"{base}/oauth/revoke",
        "response_types_supported": ["code"],
        "grant_types_supported": ["authorization_code", "refresh_token"],
        "code_challenge_methods_supported": ["S256"],
        "token_endpoint_auth_methods_supported": [
            "none",
            "client_secret_post",
            "client_secret_basic",
        ],
        "scopes_supported": ["read", "write"],
    }


@oauth_router.post(
    "/oauth/register",
    response_model=OAuthRegisterResponse,
    response_model_exclude_none=True,
    status_code=status.HTTP_201_CREATED,
)
def oauth_dynamic_client_register(
    payload: OAuthRegisterRequest, db: Session = Depends(get_db)
) -> OAuthRegisterResponse:
    """RFC 7591 Dynamic Client Registration for MCP clients."""
    cfg = get_mcp_settings(db)
    if not cfg["enabled"]:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="MCP server is currently disabled",
        )
    try:
        client, plain_secret = register_oauth_client(
            db,
            client_name=payload.client_name,
            redirect_uris=payload.redirect_uris,
            grant_types=payload.grant_types,
            token_endpoint_auth_method=payload.token_endpoint_auth_method,
        )
    except McpAuthError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.description) from exc

    return OAuthRegisterResponse(
        client_id=client.client_id,
        client_secret=plain_secret,
        client_name=client.client_name,
        redirect_uris=list(client.redirect_uris or []),
        grant_types=list(client.grant_types or ["authorization_code", "refresh_token"]),
        response_types=["code"],
        token_endpoint_auth_method=client.token_endpoint_auth_method,
        client_id_issued_at=int(client.created_at.timestamp()),
    )


@oauth_router.get("/oauth/authorize")
def oauth_authorize(
    response_type: str = Query(default=""),
    client_id: str = Query(default=""),
    redirect_uri: str = Query(default=""),
    state: str = Query(default=""),
    scope: str = Query(default=""),
    resource: str | None = Query(default=None),
    code_challenge: str = Query(default=""),
    code_challenge_method: str = Query(default=""),
    db: Session = Depends(get_db),
) -> RedirectResponse:
    """OAuth 2.1 Authorization Endpoint: validates params and delegates consent to Itera UI."""
    if not client_id:
        raise HTTPException(status_code=400, detail="Missing client_id")
    client = db.scalar(
        select(McpOAuthClient).where(
            McpOAuthClient.client_id == client_id,
            McpOAuthClient.revoked_at.is_(None),
        )
    )
    if client is None:
        raise HTTPException(status_code=400, detail="Unknown or revoked client_id")

    allowed_uris = list(client.redirect_uris or [])
    if not redirect_uri or redirect_uri not in allowed_uris:
        raise HTTPException(status_code=400, detail="Invalid or unregistered redirect_uri")

    def _error_redirect(err: str, desc: str) -> RedirectResponse:
        params: dict[str, str] = {"error": err, "error_description": desc}
        if state:
            params["state"] = state
        sep = "&" if "?" in redirect_uri else "?"
        return RedirectResponse(url=f"{redirect_uri}{sep}{urlencode(params)}", status_code=302)

    if response_type != "code":
        return _error_redirect("unsupported_response_type", "Only response_type=code is supported")
    if not code_challenge or code_challenge_method != "S256":
        return _error_redirect(
            "invalid_request", "PKCE with code_challenge_method=S256 is required"
        )

    cfg = get_mcp_settings(db)
    if not cfg["enabled"]:
        return _error_redirect("access_denied", "Itera MCP server is currently disabled")

    normalized_scope = normalize_oauth_scope(scope)
    consent_token = sign_consent_payload(
        {
            "client_id": client.client_id,
            "client_name": client.client_name,
            "redirect_uri": redirect_uri,
            "scope": normalized_scope,
            "resource": resource,
            "state": state,
            "code_challenge": code_challenge,
            "code_challenge_method": code_challenge_method,
        }
    )

    frontend_base = settings.frontend_url.rstrip("/")
    return RedirectResponse(
        url=f"{frontend_base}/mcp/authorize?consent_token={quote(consent_token, safe='')}",
        status_code=302,
    )


async def _parse_oauth_body(request: Request) -> dict[str, str]:
    content_type = request.headers.get("content-type", "").lower()
    if "application/json" in content_type:
        try:
            body = await request.json()
            if isinstance(body, dict):
                return {str(k): str(v) for k, v in body.items() if v is not None}
        except json.JSONDecodeError:
            return {}
        return {}
    form = await request.form()
    return {str(k): str(v) for k, v in form.items()}


def _extract_basic_client_credentials(request: Request) -> tuple[str | None, str | None]:
    auth_header = request.headers.get("authorization", "")
    scheme, _, encoded = auth_header.partition(" ")
    if scheme.lower() != "basic" or not encoded.strip():
        return None, None
    try:
        decoded = base64.b64decode(encoded.strip()).decode("utf-8")
    except Exception:
        return None, None
    if ":" not in decoded:
        return None, None
    cid, csec = decoded.split(":", 1)
    return unquote(cid).strip() or None, unquote(csec)


@oauth_router.post("/oauth/token")
async def oauth_token(request: Request, db: Session = Depends(get_db)) -> JSONResponse:
    """OAuth 2.1 Token Endpoint supporting authorization_code (PKCE) and refresh_token."""
    data = await _parse_oauth_body(request)
    basic_id, basic_secret = _extract_basic_client_credentials(request)
    grant_type = data.get("grant_type", "").strip()
    client_id = data.get("client_id", "").strip() or (basic_id or "")
    client_secret = data.get("client_secret") if "client_secret" in data else basic_secret

    if not client_id:
        return _oauth_error_json("invalid_request", "Missing client_id")

    try:
        if grant_type == "authorization_code":
            code = data.get("code", "").strip()
            redirect_uri = data.get("redirect_uri", "").strip()
            code_verifier = data.get("code_verifier", "").strip()
            if not code or not redirect_uri or not code_verifier:
                return _oauth_error_json(
                    "invalid_request",
                    "code, redirect_uri, and code_verifier are required",
                )
            token_payload = exchange_authorization_code(
                db,
                code=code,
                redirect_uri=redirect_uri,
                client_id=client_id,
                code_verifier=code_verifier,
                client_secret=client_secret,
            )
        elif grant_type == "refresh_token":
            refresh_tok = data.get("refresh_token", "").strip()
            if not refresh_tok:
                return _oauth_error_json("invalid_request", "refresh_token is required")
            token_payload = refresh_oauth_tokens(
                db,
                refresh_token=refresh_tok,
                client_id=client_id,
                client_secret=client_secret,
            )
        else:
            return _oauth_error_json(
                "unsupported_grant_type",
                "Supported grant types: authorization_code, refresh_token",
            )
    except McpAuthError as exc:
        return _oauth_error_json(exc.error, exc.description, status_code=exc.status_code)

    return JSONResponse(
        status_code=200,
        content=token_payload,
        headers={"Cache-Control": "no-store", "Pragma": "no-cache"},
    )


@oauth_router.post("/oauth/revoke")
async def oauth_revoke(request: Request, db: Session = Depends(get_db)) -> JSONResponse:
    """RFC 7009 Token Revocation Endpoint."""
    data = await _parse_oauth_body(request)
    basic_id, basic_secret = _extract_basic_client_credentials(request)
    raw_token = data.get("token", "").strip()
    client_id = data.get("client_id", "").strip() or basic_id
    client_secret = data.get("client_secret") if "client_secret" in data else basic_secret
    if raw_token:
        try:
            revoke_raw_token(db, raw_token, client_id=client_id, client_secret=client_secret)
        except McpAuthError as exc:
            return _oauth_error_json(exc.error, exc.description, status_code=exc.status_code)
    return JSONResponse(status_code=200, content={"revoked": True})
