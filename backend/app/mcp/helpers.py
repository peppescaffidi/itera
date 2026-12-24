from __future__ import annotations

import uuid
from contextlib import AbstractContextManager
from datetime import UTC, date, datetime, time
from typing import Any
from zoneinfo import ZoneInfo

from mcp.server.mcpserver.exceptions import ToolError
from sqlalchemy.orm import Session

from app.core.config import settings
from app.mcp.context import current_mcp_principal
from app.services.user_settings import get_user_setting


def get_db_session() -> AbstractContextManager[Session]:
    """Open an MCP DB session via app.mcp.server.mcp_db_session (preserving test monkeypatches)."""
    from app.mcp import server as mcp_srv

    return mcp_srv.mcp_db_session()


def check_write_access() -> Any:
    """Enforce write access via app.mcp.server.require_write_access."""
    from app.mcp import server as mcp_srv

    return mcp_srv.require_write_access()


def require_confirm(
    confirm: bool, action_description: str, safe_alternative: str | None = None
) -> None:
    """Guard destructive hard-delete operations behind explicit confirm=True."""
    if not confirm:
        hint = (
            f" Prefer {safe_alternative} if you want a reversible action."
            if safe_alternative
            else ""
        )
        raise ToolError(
            f"Destructive action blocked: pass confirm=True to permanently "
            f"{action_description}.{hint}"
        )


def get_principal_user_id() -> uuid.UUID:
    """Return the authenticated MCP principal's user_id."""
    principal = current_mcp_principal.get()
    if principal is None:
        raise ToolError("Unauthenticated MCP request")
    return principal.user_id


def parse_uuid(value: str | None, field_name: str) -> uuid.UUID | None:
    if value is None or not str(value).strip():
        return None
    try:
        return uuid.UUID(str(value).strip())
    except ValueError as exc:
        raise ToolError(f"Invalid UUID for {field_name}: {value}") from exc


def require_uuid(value: str | None, field_name: str) -> uuid.UUID:
    parsed = parse_uuid(value, field_name)
    if parsed is None:
        raise ToolError(f"{field_name} is required and must be a valid UUID")
    return parsed


def parse_date(value: str | None, field_name: str) -> date | None:
    if value is None or not str(value).strip():
        return None
    try:
        return date.fromisoformat(str(value).strip())
    except ValueError as exc:
        raise ToolError(f"Invalid ISO date (YYYY-MM-DD) for {field_name}: {value}") from exc


def parse_time(value: str | None, field_name: str) -> time | None:
    if value is None or not str(value).strip():
        return None
    try:
        return time.fromisoformat(str(value).strip())
    except ValueError as exc:
        raise ToolError(f"Invalid ISO time (HH:MM) for {field_name}: {value}") from exc


def norm_key(text: str | None) -> str:
    if not text:
        return ""
    return " ".join(text.strip().lower().split())


def get_work_prefs(db: Session) -> tuple[str, int, int]:
    val = get_user_setting(db, "ai_settings") or {}
    tz_name = str(val.get("timezone") or settings.app_timezone)
    work_start = int(val.get("work_start_hour", 8))
    work_end = int(val.get("work_end_hour", 20))
    return tz_name, work_start, work_end


def today_for_user(db: Session) -> date:
    tz_name, _, _ = get_work_prefs(db)
    return datetime.now(ZoneInfo(tz_name)).date()


def ensure_utc(dt: datetime | None) -> datetime | None:
    if dt is None:
        return None
    if dt.tzinfo is None:
        return dt.replace(tzinfo=UTC)
    return dt.astimezone(UTC)


def validate_clear_fields(clear_fields: list[str] | None, allowed: set[str]) -> set[str]:
    if not clear_fields:
        return set()
    normalized = {str(f).strip() for f in clear_fields if str(f).strip()}
    invalid = normalized - allowed
    if invalid:
        raise ToolError(
            f"Unsupported field(s) in clear_fields: {sorted(invalid)}. Allowed: {sorted(allowed)}"
        )
    return normalized
