from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar

from mcp.server.mcpserver.exceptions import ToolError
from sqlalchemy.orm import Session

from app.core.database import set_rls_user_context
from app.services.mcp_auth import McpPrincipal

current_mcp_principal: ContextVar[McpPrincipal | None] = ContextVar(
    "current_mcp_principal", default=None
)


@contextmanager
def mcp_db_session() -> Iterator[Session]:
    """Open a SQLAlchemy session using app.main.SessionLocal (respecting test overrides)."""
    import app.main as app_main

    db = app_main.SessionLocal()
    try:
        principal = current_mcp_principal.get()
        if principal is not None:
            set_rls_user_context(db, principal.user_id)
        yield db
    finally:
        db.close()


def require_write_access() -> McpPrincipal:
    """Ensure the current MCP caller is allowed to mutate Itera data."""
    principal = current_mcp_principal.get()
    if principal is None:
        raise ToolError("Unauthenticated MCP request")
    if not principal.can_write:
        if principal.read_only_global:
            raise ToolError(
                "Itera MCP server is currently in read-only mode. "
                "Ask the user to disable Read-Only Mode in Itera Settings to perform write actions."
            )
        raise ToolError("This MCP token only has read scope and cannot perform write actions.")
    return principal
