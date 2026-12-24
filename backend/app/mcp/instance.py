from __future__ import annotations

from mcp.server import MCPServer

MCP_INSTRUCTIONS = (
    "Itera is the user's personal GTD & Life OS (tasks, projects, areas, annual plans & goals, "
    "weekly reviews, Obsidian-style Wiki & daily notes, Google Calendar schedule, Habit Tracker, "
    "Apple Health summary, saved Places & Mission Map visits, and Tempo Libero library for books, "
    "courses, movies, podcasts, videos, series, and games). "
    "SAFETY: Destructive hard-delete operations require explicit `confirm=True` (prefer safe "
    "alternatives like `archive_task`, `update_project(is_archived=True)`, or "
    "`update_habit(status='archived')` unless the user explicitly asks to permanently delete). "
    "To clear optional nullable fields on update tools (`update_task`, `update_project`, "
    "`update_goal`, `update_annual_plan`, `update_quarter`, `update_habit`, "
    "`update_leisure_item`), pass their names in `clear_fields=[...]`. "
    "For Habits: use list_habits, get_habit, and get_habit_history to inspect active habits, "
    "progress, streaks, linked tasks, and at-risk streaks (can_freeze_previous_period); use "
    "log_habit to record completions or quantitative values (source='mcp'), freeze_habit_streak "
    "to apply a monthly streak freeze on a missed period, create_habit/update_habit to create, "
    "edit, pause, or archive habits, create_task_from_habit to create a linked recurring task, "
    "delete_habit_log to remove a specific habit log entry (e.g. an accidental manual log), and "
    "create_task/update_task with habit_id to link tasks to habits. "
    "When recommending books or media to add for approval, first call get_leisure_overview "
    "to inspect taste profile, rated/completed reviews, active backlog, and previously rejected "
    "titles; ask the user how many items (X) to add if not specified; then call "
    "suggest_leisure_items so items enter the 'Da approvare' (suggested) queue. "
    "When the user asks for podcast or episode recommendations based on what they already listen "
    "to, call get_leisure_overview(category='podcast') (or get_leisure_overview()) to inspect "
    "podcast_summary (aggregated followed/listened shows + recent completed episodes) as well as "
    "active/backlog/rejected items; use list_leisure_items(category='podcast', show_title=...) to "
    "drill down into a specific show; and include show_title when calling suggest_leisure_items "
    "or create_leisure_item for podcast episodes. "
    "When the user pastes a link to a course/book/video they are following, infer metadata "
    "(or call inspect_url as fallback), check list_areas_and_projects / list_goals if helpful, "
    "and call create_leisure_item with the deduced fields. "
    "For Wiki notes: use get_wiki_tree to discover folders and notes, "
    "get_wiki_note(today_daily=True) "
    "for today's daily note, save_wiki_note to create/update markdown notes (preserving etag when "
    "editing), and manage_wiki_links to connect notes with tasks, projects, or goals."
)

mcp_server = MCPServer(
    name="Itera",
    title="Itera — Personal GTD & Life OS",
    description=(
        "Access and manage Itera tasks, projects, annual plans & goals, weekly reviews, "
        "wiki notes, calendar schedule, habits, Apple Health, places/visits, and leisure library."
    ),
    instructions=MCP_INSTRUCTIONS,
    version="0.2.0",
)
