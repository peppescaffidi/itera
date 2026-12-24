from __future__ import annotations

import contextlib
from datetime import UTC, datetime, time, timedelta
from typing import Any, Literal
from zoneinfo import ZoneInfo

from mcp.server.mcpserver.exceptions import ToolError
from sqlalchemy import select

from app.api.v1.calendar import _to_status_out
from app.mcp.helpers import (
    check_write_access,
    get_db_session,
    get_work_prefs,
    parse_date,
)
from app.mcp.instance import mcp_server
from app.models.calendar import CalendarConnection, CalendarEventCache
from app.services.calendar import CalendarServiceError, compute_free_slots, sync_calendar_events


@mcp_server.tool()
def get_calendar_schedule(
    start_date: str | None = None,
    end_date: str | None = None,
) -> dict[str, Any]:
    """Read Google Calendar events and computed free slots for a date range (YYYY-MM-DD).
    Defaults to today through +2 days.
    """
    with get_db_session() as db:
        tz_name, work_start, work_end = get_work_prefs(db)
        tz = ZoneInfo(tz_name)
        today = datetime.now(tz).date()
        start = parse_date(start_date, "start_date") or today
        end = parse_date(end_date, "end_date") or (start + timedelta(days=2))
        if end < start:
            raise ToolError("end_date cannot be before start_date")
        if (end - start).days > 31:
            end = start + timedelta(days=31)

        conn = db.scalar(select(CalendarConnection).where(CalendarConnection.provider == "google"))
        if conn is None:
            return {
                "connected": False,
                "start_date": start.isoformat(),
                "end_date": end.isoformat(),
                "events": [],
                "free_slots": [],
            }

        range_start = datetime.combine(start, time.min, tzinfo=tz).astimezone(UTC)
        range_end = datetime.combine(end, time.max, tzinfo=tz).astimezone(UTC)
        events = db.scalars(
            select(CalendarEventCache)
            .where(
                CalendarEventCache.connection_id == conn.id,
                CalendarEventCache.end_at > range_start,
                CalendarEventCache.start_at < range_end,
            )
            .order_by(CalendarEventCache.start_at.asc())
        ).all()

        free_slots = compute_free_slots(
            events,
            start,
            end,
            tz_name=tz_name,
            work_start_hour=work_start,
            work_end_hour=work_end,
        )
        return {
            "connected": True,
            "timezone": tz_name,
            "start_date": start.isoformat(),
            "end_date": end.isoformat(),
            "last_synced_at": conn.last_synced_at.isoformat() if conn.last_synced_at else None,
            "events": [
                {
                    "id": str(ev.id),
                    "title": ev.title,
                    "start_at": ev.start_at.isoformat(),
                    "end_at": ev.end_at.isoformat(),
                    "is_all_day": ev.is_all_day,
                    "location": ev.location,
                }
                for ev in events
            ],
            "free_slots": [
                {
                    "date": s.date.isoformat(),
                    "start_at": s.start_at.isoformat(),
                    "end_at": s.end_at.isoformat(),
                    "duration_minutes": s.duration_minutes,
                }
                for s in free_slots
            ],
        }


@mcp_server.tool()
async def manage_calendar(
    action: Literal["status", "sync", "select_calendars"] = "status",
    selected_calendar_ids: list[str] | None = None,
) -> dict[str, Any]:
    """Check Google Calendar connection status, trigger a manual sync, or update selected
    calendar IDs.
    - action='status': read-only status (email, available/selected calendars, last_synced_at).
    - action='sync': force refresh events (-1d..+14d) from Google Calendar.
    - action='select_calendars': update selected_calendar_ids and refresh cache.
    """
    if action != "status":
        check_write_access()

    with get_db_session() as db:
        conn = db.scalar(select(CalendarConnection).where(CalendarConnection.provider == "google"))
        if action == "status":
            return _to_status_out(conn).model_dump(mode="json")

        if conn is None:
            raise ToolError("Google Calendar is not connected. Connect it in Itera Settings first.")

        tz_name, _, _ = get_work_prefs(db)

        if action == "sync":
            try:
                count = await sync_calendar_events(db, conn, tz_name=tz_name)
            except CalendarServiceError as exc:
                raise ToolError(f"Google Calendar sync failed: {exc}") from exc
            db.refresh(conn)
            return {
                "synced_events": count,
                "last_synced_at": (conn.last_synced_at or datetime.now(UTC)).isoformat(),
            }

        if not selected_calendar_ids:
            raise ToolError("selected_calendar_ids must be a non-empty list of calendar IDs")
        conn.selected_calendar_ids = selected_calendar_ids
        db.commit()
        db.refresh(conn)
        with contextlib.suppress(CalendarServiceError):
            await sync_calendar_events(db, conn, tz_name=tz_name)
        db.refresh(conn)
        return _to_status_out(conn).model_dump(mode="json")
