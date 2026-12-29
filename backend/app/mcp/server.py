from __future__ import annotations

from mcp.server.streamable_http_manager import StreamableHTTPSessionManager
from mcp.server.transport_security import TransportSecuritySettings

# Re-export context & metadata helpers so existing monkeypatches on app.mcp.server.* keep working
from app.core.extensions import get_mcp_registrars, load_extensions
from app.mcp.context import mcp_db_session, require_write_access
from app.mcp.instance import MCP_INSTRUCTIONS, mcp_server

# Import all tool modules to register their @mcp_server.tool() handlers and re-export functions
from app.mcp.tools.calendar import get_calendar_schedule, manage_calendar
from app.mcp.tools.core import (
    create_project,
    delete_project,
    get_overview,
    list_areas_and_projects,
    update_project,
)
from app.mcp.tools.goals import (
    create_goal,
    delete_goal,
    get_annual_plan,
    get_annual_plan_one_pager,
    get_goal,
    link_smart_action_to_task,
    list_goals,
    reorder_goals,
    update_annual_plan,
    update_goal,
    update_quarter,
    update_quarterly_review,
)
from app.mcp.tools.habits import (
    create_habit,
    create_task_from_habit,
    delete_habit,
    delete_habit_log,
    freeze_habit_streak,
    get_habit,
    get_habit_history,
    list_habits,
    log_habit,
    update_habit,
)
from app.mcp.tools.health import health_data
from app.mcp.tools.leisure import (
    create_leisure_item,
    delete_leisure_item,
    get_leisure_item,
    get_leisure_overview,
    inspect_url,
    list_leisure_items,
    promote_leisure_to_task,
    suggest_leisure_items,
    sync_spotify_podcasts,
    update_leisure_item,
    update_leisure_profile,
)
from app.mcp.tools.places import manage_location_visits, manage_places
from app.mcp.tools.tasks import (
    archive_task,
    complete_task,
    create_task,
    delete_task,
    get_task_counts,
    list_tasks,
    quick_add_task,
    update_task,
)
from app.mcp.tools.weekly_reviews import get_weekly_review, update_weekly_review
from app.mcp.tools.wiki import (
    get_wiki_note,
    get_wiki_tree,
    manage_wiki_folder,
    manage_wiki_links,
    move_or_delete_wiki_note,
    save_wiki_note,
)
from app.services.url_metadata import fetch_url_metadata

# ---------------------------------------------------------------------------
# MCP Prompts (Guided Workflows)
# ---------------------------------------------------------------------------


@mcp_server.prompt()
def recommend_books(count: int | None = None) -> str:
    """Guided workflow: analyze read books, reviews, active list, and taste profile to suggest
    new books into Itera's 'Da approvare' queue.
    """
    count_instr = (
        f"L'utente desidera {count} consigli."
        if count
        else (
            "Chiedi all'utente quanti libri (X) vuole far aggiungere in 'Da approvare' "
            "prima di chiamare suggest_leisure_items."
        )
    )
    return (
        "Segui questi passi per consigliare nuovi libri su Itera:\n"
        "1. Chiama `get_leisure_overview(category='book')` per leggere profilo gusti, libri letti "
        "con voti/recensioni, libri in corso, in pausa, da iniziare, già proposti e scartati.\n"
        f"2. {count_instr}\n"
        "3. Fai una ricerca (o usa le tue conoscenze) per proporre titoli pertinenti evitando "
        "qualsiasi libro già presente o scartato.\n"
        "4. Chiama `suggest_leisure_items` inserendo per ciascun libro titolo, autore (`creator`), "
        "tag pertinenti e una breve motivazione personalizzata nel campo `notes`."
    )


@mcp_server.prompt()
def add_course_from_url(url: str) -> str:
    """Guided workflow: inspect a course URL and add it to Itera Tempo Libero prefilled."""
    return (
        f"L'utente sta seguendo questo corso: {url}\n"
        "1. Analizza la pagina del link (usando il tuo browsing o chiamando `inspect_url` "
        "come fallback) per ricavare titolo, autore/piattaforma (`creator`), durata stimata "
        "(`estimated_minutes`), descrizione (`notes`) e tag.\n"
        "2. Chiama `list_areas_and_projects` (e se utile `list_goals`) per collegare "
        "l'area o l'obiettivo più adatto.\n"
        "3. Chiama `create_leisure_item` con `category='course'`, `status='in_progress'`, "
        "`url` e tutti i campi dedotti."
    )


@mcp_server.prompt()
def daily_briefing() -> str:
    """Guided workflow: generate a concise Italian GTD daily briefing from tasks and calendar."""
    return (
        "Chiama `get_overview` e `get_calendar_schedule` per oggi, poi fornisci un briefing "
        "conciso in italiano con: 1) priorità assolute/scaduti, 2) impegni a calendario e slot "
        "liberi consigliati per il deep work, 3) eventuali proposte in 'Da approvare'."
    )


_active_session_manager: StreamableHTTPSessionManager | None = None


def create_mcp_session_manager() -> StreamableHTTPSessionManager:
    """Create a fresh stateless StreamableHTTPSessionManager for each app lifespan."""
    global _active_session_manager
    mcp_server.streamable_http_app(
        streamable_http_path="/mcp",
        json_response=True,
        stateless_http=True,
        transport_security=TransportSecuritySettings(enable_dns_rebinding_protection=False),
    )
    _active_session_manager = mcp_server.session_manager
    return _active_session_manager


def get_active_session_manager() -> StreamableHTTPSessionManager:
    """Return the active StreamableHTTPSessionManager started by FastAPI lifespan."""
    if _active_session_manager is None:
        raise RuntimeError("MCP session manager is not initialized")
    return _active_session_manager


def clear_active_session_manager() -> None:
    """Reset the active session manager reference on shutdown."""
    global _active_session_manager
    _active_session_manager = None


__all__ = [
    "MCP_INSTRUCTIONS",
    "mcp_server",
    "mcp_db_session",
    "require_write_access",
    "fetch_url_metadata",
    "create_mcp_session_manager",
    "get_active_session_manager",
    "clear_active_session_manager",
    # Core & Projects
    "get_overview",
    "list_areas_and_projects",
    "create_project",
    "update_project",
    "delete_project",
    # Tasks
    "list_tasks",
    "get_task_counts",
    "create_task",
    "quick_add_task",
    "update_task",
    "complete_task",
    "archive_task",
    "delete_task",
    # Annual Plans & Goals
    "get_annual_plan",
    "get_annual_plan_one_pager",
    "update_annual_plan",
    "update_quarter",
    "update_quarterly_review",
    "list_goals",
    "get_goal",
    "create_goal",
    "update_goal",
    "reorder_goals",
    "link_smart_action_to_task",
    "delete_goal",
    # Habits
    "list_habits",
    "get_habit",
    "get_habit_history",
    "create_habit",
    "update_habit",
    "log_habit",
    "freeze_habit_streak",
    "delete_habit_log",
    "create_task_from_habit",
    "delete_habit",
    # Leisure & Podcasts
    "get_leisure_overview",
    "list_leisure_items",
    "get_leisure_item",
    "create_leisure_item",
    "suggest_leisure_items",
    "update_leisure_item",
    "update_leisure_profile",
    "promote_leisure_to_task",
    "delete_leisure_item",
    "sync_spotify_podcasts",
    "inspect_url",
    # Calendar
    "get_calendar_schedule",
    "manage_calendar",
    # Weekly Reviews
    "get_weekly_review",
    "update_weekly_review",
    # Wiki
    "get_wiki_tree",
    "get_wiki_note",
    "save_wiki_note",
    "move_or_delete_wiki_note",
    "manage_wiki_folder",
    "manage_wiki_links",
    # Places & Location Visits
    "manage_places",
    "manage_location_visits",
    # Health
    "health_data",
]

load_extensions()
for _registrar in get_mcp_registrars():
    _registrar(mcp_server, __all__)
