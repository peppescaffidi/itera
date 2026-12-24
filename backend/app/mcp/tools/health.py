from __future__ import annotations

from typing import Any, Literal

from mcp.server.mcpserver.exceptions import ToolError

from app.mcp.helpers import check_write_access, get_db_session, parse_date
from app.mcp.instance import mcp_server
from app.services.health import (
    build_health_settings_out,
    build_health_summary,
    list_sleep_nights,
    list_workouts,
    update_health_settings,
)


@mcp_server.tool()
def health_data(
    action: Literal["summary", "sleep", "workouts", "get_settings", "update_settings"] = "summary",
    days: int = 14,
    start_date: str | None = None,
    end_date: str | None = None,
    counted_only: bool = False,
    enabled: bool | None = None,
    min_workout_minutes: int | None = None,
    excluded_workout_types: list[str] | None = None,
    auto_complete_linked_tasks: bool | None = None,
    backfill_days: int | None = None,
) -> dict[str, Any] | list[dict[str, Any]]:
    """Read Apple Health sleep/workout metrics synced from iOS, or inspect/update Health settings.
    - action='summary': aggregated sleep & workout summary for the last `days` (1..90).
    - action='sleep': nightly sleep records in [start_date, end_date].
    - action='workouts': workouts in [start_date, end_date] (optional `counted_only=True`).
    - action='get_settings': read Health integration preferences.
    - action='update_settings': update Health integration preferences (requires write access).
    """
    if action == "update_settings":
        check_write_access()
        if min_workout_minutes is not None and not (1 <= min_workout_minutes <= 180):
            raise ToolError("min_workout_minutes must be between 1 and 180")
        if backfill_days is not None and not (1 <= backfill_days <= 90):
            raise ToolError("backfill_days must be between 1 and 90")

    with get_db_session() as db:
        if action == "summary":
            clamped_days = max(1, min(days, 90))
            return build_health_summary(db, days=clamped_days).model_dump(mode="json")

        if action == "sleep":
            s_date = parse_date(start_date, "start_date")
            e_date = parse_date(end_date, "end_date")
            if s_date and e_date and s_date > e_date:
                raise ToolError("start_date cannot be after end_date")
            return [
                row.model_dump(mode="json")
                for row in list_sleep_nights(db, start_date=s_date, end_date=e_date)
            ]

        if action == "workouts":
            s_date = parse_date(start_date, "start_date")
            e_date = parse_date(end_date, "end_date")
            if s_date and e_date and s_date > e_date:
                raise ToolError("start_date cannot be after end_date")
            return [
                row.model_dump(mode="json")
                for row in list_workouts(
                    db, start_date=s_date, end_date=e_date, counted_only=counted_only
                )
            ]

        if action == "get_settings":
            return build_health_settings_out(db).model_dump(mode="json")

        update_health_settings(
            db,
            enabled=enabled,
            min_workout_minutes=min_workout_minutes,
            excluded_workout_types=excluded_workout_types,
            auto_complete_linked_tasks=auto_complete_linked_tasks,
            backfill_days=backfill_days,
        )
        return build_health_settings_out(db).model_dump(mode="json")
