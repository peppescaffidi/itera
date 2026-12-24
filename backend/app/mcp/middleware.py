from __future__ import annotations

import json
from typing import Any

from starlette.requests import Request
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from app.mcp.context import current_mcp_principal, mcp_db_session
from app.mcp.server import get_active_session_manager
from app.services.mcp_auth import authenticate_mcp_bearer, resolve_public_base_url

_DEFAULT_ALLOW_HEADERS = (
    b"Authorization, Content-Type, Accept, Mcp-Session-Id, MCP-Protocol-Version, Last-Event-ID"
)

_MCP_CORS_HEADERS: list[tuple[bytes, bytes]] = [
    (b"access-control-allow-origin", b"*"),
    (b"access-control-allow-methods", b"GET, POST, DELETE, OPTIONS"),
    (b"access-control-allow-headers", _DEFAULT_ALLOW_HEADERS),
    (b"access-control-expose-headers", b"WWW-Authenticate, Mcp-Session-Id"),
    (b"access-control-max-age", b"600"),
]


def _preflight_cors_headers(scope: Scope) -> list[tuple[bytes, bytes]]:
    req_headers = dict((k.lower(), v) for k, v in scope.get("headers", [])).get(
        b"access-control-request-headers"
    )
    allow_headers = req_headers if req_headers else _DEFAULT_ALLOW_HEADERS
    return [
        (b"allow", b"GET, POST, DELETE, OPTIONS"),
        (b"access-control-allow-origin", b"*"),
        (b"access-control-allow-methods", b"GET, POST, DELETE, OPTIONS"),
        (b"access-control-allow-headers", allow_headers),
        (b"access-control-expose-headers", b"WWW-Authenticate, Mcp-Session-Id"),
        (b"access-control-max-age", b"600"),
        (b"content-length", b"0"),
    ]


def _is_public_mcp_or_oauth_path(path: str) -> bool:
    return (
        path in {"/mcp", "/mcp/"} or path.startswith("/.well-known/") or path.startswith("/oauth/")
    )


class PublicMcpCorsMiddleware:
    """Apply open non-credentialed CORS on /mcp, /.well-known/*, and /oauth/* for web MCP clients,
    leaving strict origin-checked CORS on /api/v1/* untouched.
    """

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        path = scope.get("path", "")
        if not _is_public_mcp_or_oauth_path(path):
            await self.app(scope, receive, send)
            return

        if scope.get("method", "").upper() == "OPTIONS":
            await send(
                {
                    "type": "http.response.start",
                    "status": 204,
                    "headers": _preflight_cors_headers(scope),
                }
            )
            await send({"type": "http.response.body", "body": b""})
            return

        async def send_with_cors(message: Message) -> None:
            if message["type"] == "http.response.start":
                existing = [
                    (k, v)
                    for k, v in message.get("headers", [])
                    if not k.lower().startswith(b"access-control-")
                ]
                message = {**message, "headers": [*existing, *_MCP_CORS_HEADERS]}
            await send(message)

        await self.app(scope, receive, send_with_cors)


class McpAsgiApp:
    """ASGI endpoint enforcing OAuth 2.1 / PAT Bearer auth before delegating to MCPServer."""

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            return

        if scope.get("method", "").upper() == "OPTIONS":
            await send(
                {
                    "type": "http.response.start",
                    "status": 204,
                    "headers": _preflight_cors_headers(scope),
                }
            )
            await send({"type": "http.response.body", "body": b""})
            return

        request = Request(scope, receive=receive)
        auth_header = request.headers.get("authorization", "")
        scheme, _, raw_token = auth_header.partition(" ")
        raw_token = raw_token.strip()

        principal = None
        if scheme.lower() == "bearer" and raw_token:
            with mcp_db_session() as db:
                principal = authenticate_mcp_bearer(db, raw_token)

        if principal is None:
            base_url = resolve_public_base_url(request)
            www_auth = f'Bearer resource_metadata="{base_url}/.well-known/oauth-protected-resource"'
            body = json.dumps(
                {
                    "error": "unauthorized",
                    "error_description": "Valid OAuth 2.1 Bearer token or MCP PAT required",
                }
            ).encode("utf-8")
            headers = [
                (b"content-type", b"application/json"),
                (b"www-authenticate", www_auth.encode("utf-8")),
                (b"cache-control", b"no-store"),
                (b"content-length", str(len(body)).encode("ascii")),
            ]
            await send({"type": "http.response.start", "status": 401, "headers": headers})
            await send({"type": "http.response.body", "body": body})
            return

        ctx_token = current_mcp_principal.set(principal)
        try:
            session_manager = get_active_session_manager()
            await session_manager.handle_request(scope, receive, send)
        finally:
            current_mcp_principal.reset(ctx_token)


mcp_asgi_app: Any = McpAsgiApp()
