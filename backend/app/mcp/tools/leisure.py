from __future__ import annotations

from collections import Counter
from datetime import UTC, datetime
from typing import Any, Literal

from mcp.server.mcpserver.exceptions import ToolError
from pydantic import ValidationError
from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from app.api.v1.leisure import _to_leisure_out
from app.mcp.helpers import (
    check_write_access,
    ensure_utc,
    get_db_session,
    norm_key,
    parse_uuid,
    require_confirm,
    require_uuid,
    validate_clear_fields,
)
from app.mcp.instance import mcp_server
from app.models.area import Area
from app.models.goal import Goal
from app.models.leisure import LeisureCategory, LeisureItem, LeisureSource, LeisureStatus
from app.models.media_connection import MediaConnection
from app.models.task import Task
from app.schemas.leisure import LeisureItemCreate, LeisureItemUpdate, LeisureProfileUpdate
from app.services.activity_logger import log_task_created, sync_today_daily_note_safe
from app.services.ai_context import LEISURE_PROFILE_KEY, load_leisure_profile
from app.services.podcast_sync import get_podcast_sync_settings
from app.services.spotify import (
    SpotifyServiceError,
    is_spotify_configured,
)
from app.services.spotify import (
    sync_spotify_podcasts as run_spotify_sync,
)
from app.services.task_completion import load_task_out
from app.services.url_metadata import UrlMetadataError
from app.services.user_settings import set_user_setting

_AUTO_SYNCED_SOURCES = frozenset({LeisureSource.APPLE_PODCASTS.value, LeisureSource.SPOTIFY.value})
_MIN_UTC = datetime.min.replace(tzinfo=UTC)

_LEISURE_CLEARABLE_FIELDS = {
    "creator",
    "show_title",
    "url",
    "energy_level",
    "estimated_minutes",
    "progress_note",
    "rating",
    "notes",
    "area_id",
    "goal_id",
}


def _item_last_played_at(item: LeisureItem) -> datetime | None:
    dt = ensure_utc(item.completed_at) or ensure_utc(item.started_at)
    if dt is None and isinstance(item.external_metadata, dict):
        raw_played = item.external_metadata.get("last_played_at")
        if isinstance(raw_played, str) and raw_played.strip():
            try:
                dt = ensure_utc(datetime.fromisoformat(raw_played.replace("Z", "+00:00")))
            except ValueError:
                dt = None
    if dt is not None:
        return dt
    if item.status == LeisureStatus.TO_CONSUME.value:
        return None
    return ensure_utc(item.updated_at)


def _notes_snippet(item: LeisureItem, max_len: int = 180) -> str | None:
    raw = (item.notes or "").strip()
    if not raw and isinstance(item.external_metadata, dict):
        provider_desc = item.external_metadata.get("provider_description")
        if isinstance(provider_desc, str):
            raw = provider_desc.strip()
    if not raw:
        return None
    compact = " ".join(raw.split())
    if len(compact) <= max_len:
        return compact
    return compact[: max_len - 1].rstrip() + "…"


def _is_auto_synced_unrated_podcast(item: LeisureItem) -> bool:
    return (
        item.category == LeisureCategory.PODCAST.value
        and item.source in _AUTO_SYNCED_SOURCES
        and item.rating is None
    )


def _maybe_lazy_refresh_spotify(db: Session) -> None:
    try:
        from app.services.spotify import maybe_sync_spotify_if_stale_sync
    except ImportError:
        return
    try:
        maybe_sync_spotify_if_stale_sync(db)
    except Exception:
        return


def _completed_sort_key(item: LeisureItem) -> tuple[bool, datetime, datetime, datetime]:
    completed_dt = ensure_utc(item.completed_at)
    updated_dt = ensure_utc(item.updated_at) or _MIN_UTC
    created_dt = ensure_utc(item.created_at) or _MIN_UTC
    return (completed_dt is not None, completed_dt or _MIN_UTC, updated_dt, created_dt)


def _build_podcast_summary(
    items: list[LeisureItem],
    *,
    recent_limit: int,
    truncated_completed_episodes: int,
) -> dict[str, Any]:
    podcast_items = [
        it
        for it in items
        if it.category == LeisureCategory.PODCAST.value
        and it.status not in (LeisureStatus.REJECTED.value, LeisureStatus.SUGGESTED.value)
    ]

    buckets: dict[str, dict[str, Any]] = {}
    for item in podcast_items:
        raw_show = (item.show_title or "").strip() or (item.creator or "").strip()
        if not raw_show:
            continue
        key = norm_key(raw_show)
        played_dt = _item_last_played_at(item)
        bucket = buckets.get(key)
        if bucket is None:
            bucket = {
                "show_title": raw_show,
                "from_show_title": bool((item.show_title or "").strip()),
                "creator": (item.creator or "").strip() or None,
                "completed_count": 0,
                "in_progress_count": 0,
                "to_consume_count": 0,
                "ratings": [],
                "last_played_dt": played_dt,
                "sources": set(),
                "tag_counts": Counter(),
            }
            buckets[key] = bucket
        else:
            if not bucket["from_show_title"] and (item.show_title or "").strip():
                bucket["show_title"] = (item.show_title or "").strip()
                bucket["from_show_title"] = True
            if bucket["creator"] is None and (item.creator or "").strip():
                bucket["creator"] = (item.creator or "").strip()
            if played_dt is not None and (
                bucket["last_played_dt"] is None or played_dt > bucket["last_played_dt"]
            ):
                bucket["last_played_dt"] = played_dt

        if item.status == LeisureStatus.COMPLETED.value:
            bucket["completed_count"] += 1
        elif item.status == LeisureStatus.IN_PROGRESS.value:
            bucket["in_progress_count"] += 1
        elif item.status == LeisureStatus.TO_CONSUME.value:
            bucket["to_consume_count"] += 1

        if item.rating is not None:
            bucket["ratings"].append(item.rating)
        if item.source:
            bucket["sources"].add(item.source)
        for tag in item.tags or []:
            cleaned_tag = str(tag).strip()
            if cleaned_tag:
                bucket["tag_counts"][cleaned_tag] += 1

    sorted_buckets = list(buckets.values())
    sorted_buckets.sort(key=lambda b: b["show_title"].lower())
    sorted_buckets.sort(
        key=lambda b: (
            b["last_played_dt"] is not None,
            b["last_played_dt"] or _MIN_UTC,
            b["completed_count"] + b["in_progress_count"],
        ),
        reverse=True,
    )

    shows = [
        {
            "show_title": b["show_title"],
            "creator": b["creator"],
            "completed_count": b["completed_count"],
            "in_progress_count": b["in_progress_count"],
            "to_consume_count": b["to_consume_count"],
            "avg_rating": round(sum(b["ratings"]) / len(b["ratings"]), 1) if b["ratings"] else None,
            "last_played_at": b["last_played_dt"].isoformat() if b["last_played_dt"] else None,
            "sources": sorted(b["sources"]),
            "top_tags": [
                tag
                for tag, _ in sorted(b["tag_counts"].items(), key=lambda kv: (-kv[1], kv[0]))[:5]
            ],
        }
        for b in sorted_buckets
    ]

    completed_podcasts = sorted(
        (it for it in podcast_items if it.status == LeisureStatus.COMPLETED.value),
        key=_completed_sort_key,
        reverse=True,
    )
    total_in_progress = sum(
        1 for it in podcast_items if it.status == LeisureStatus.IN_PROGRESS.value
    )

    recent_completed = [
        {
            "id": str(it.id),
            "show_title": it.show_title,
            "title": it.title,
            "creator": it.creator,
            "source": it.source,
            "rating": it.rating,
            "completed_at": it.completed_at.isoformat() if it.completed_at else None,
            "tags": list(it.tags or []),
            "notes_snippet": _notes_snippet(it, max_len=180),
        }
        for it in completed_podcasts[:recent_limit]
    ]

    return {
        "shows": shows,
        "total_completed_episodes": len(completed_podcasts),
        "total_in_progress_episodes": total_in_progress,
        "recent_completed_episodes": recent_completed,
        "truncated_completed_episodes": truncated_completed_episodes,
        "drilldown_hint": (
            "Use list_leisure_items(category='podcast', show_title=...) to inspect "
            "older or show-specific episodes."
        ),
    }


def _find_duplicate_leisure(
    db: Session,
    *,
    title: str,
    category: str,
    url: str | None,
    show_title: str | None = None,
) -> LeisureItem | None:
    norm_title = norm_key(title)
    norm_url = norm_key(url).rstrip("/") if url else ""
    norm_show = norm_key(show_title)
    existing = db.scalars(select(LeisureItem)).all()
    for item in existing:
        if norm_url and item.url and norm_key(item.url).rstrip("/") == norm_url:
            return item
        if (
            category == LeisureCategory.PODCAST.value
            and item.category == LeisureCategory.PODCAST.value
        ):
            existing_show = norm_key(item.show_title) or norm_key(item.creator)
            if norm_show and existing_show:
                if norm_show == existing_show and norm_title and norm_key(item.title) == norm_title:
                    return item
            elif norm_title and norm_key(item.title) == norm_title:
                return item
        elif norm_title and item.category == category and norm_key(item.title) == norm_title:
            return item
    return None


def _serialize_leisure_item(item: LeisureItem) -> dict[str, Any]:
    return _to_leisure_out(item).model_dump(mode="json")


@mcp_server.tool()
def get_leisure_overview(
    category: Literal["book", "movie", "series", "video", "course", "podcast", "game"]
    | None = None,
) -> dict[str, Any]:
    """Return the user's complete Tempo Libero context for recommendations: taste profile
    (bio_preferences, favorite_tags, avoid_tags), completed items with ratings & reviews (notes),
    in_progress, paused, to_consume, pending 'suggested' items, previously 'rejected' titles
    that should NOT be recommended again, and (when category is None or 'podcast') an aggregated
    podcast_summary of followed/listened shows + recent completed episodes.
    """
    with get_db_session() as db:
        include_podcasts = category in (None, LeisureCategory.PODCAST.value)
        if include_podcasts:
            _maybe_lazy_refresh_spotify(db)

        profile = load_leisure_profile(db)
        stmt = select(LeisureItem).options(
            joinedload(LeisureItem.area),
            joinedload(LeisureItem.goal),
            joinedload(LeisureItem.linked_task),
        )
        if category is not None:
            stmt = stmt.where(LeisureItem.category == category)
        stmt = stmt.order_by(LeisureItem.updated_at.desc(), LeisureItem.created_at.desc())
        items = db.scalars(stmt).all()

        grouped: dict[str, list[dict[str, Any]]] = {
            "in_progress": [],
            "paused": [],
            "to_consume": [],
            "suggested": [],
            "completed": [],
            "dropped": [],
            "rejected": [],
        }
        completed_items: list[LeisureItem] = []

        for item in items:
            if item.status == LeisureStatus.COMPLETED.value:
                completed_items.append(item)
                continue
            bucket = grouped.get(item.status)
            if bucket is None:
                continue
            if item.status == LeisureStatus.REJECTED.value:
                bucket.append(
                    {
                        "id": str(item.id),
                        "title": item.title,
                        "creator": item.creator,
                        "category": item.category,
                    }
                )
            else:
                bucket.append(_serialize_leisure_item(item))

        completed_items.sort(key=_completed_sort_key, reverse=True)
        auto_synced_cap = 50 if category == LeisureCategory.PODCAST.value else 30
        auto_synced_kept = 0
        truncated_completed_episodes = 0

        for item in completed_items:
            if _is_auto_synced_unrated_podcast(item):
                if auto_synced_kept < auto_synced_cap:
                    grouped["completed"].append(_serialize_leisure_item(item))
                    auto_synced_kept += 1
                else:
                    truncated_completed_episodes += 1
            else:
                grouped["completed"].append(_serialize_leisure_item(item))

        podcast_summary = (
            _build_podcast_summary(
                items,
                recent_limit=auto_synced_cap,
                truncated_completed_episodes=truncated_completed_episodes,
            )
            if include_podcasts
            else None
        )

        return {
            "category_filter": category,
            "profile": profile.model_dump(mode="json"),
            "podcast_summary": podcast_summary,
            **grouped,
        }


@mcp_server.tool()
def list_leisure_items(
    view: Literal["active", "suggested", "history", "all"] = "all",
    status: Literal[
        "suggested", "to_consume", "in_progress", "paused", "completed", "dropped", "rejected"
    ]
    | None = None,
    category: Literal["book", "movie", "series", "video", "course", "podcast", "game"]
    | None = None,
    energy_level: Literal["low", "medium", "high"] | None = None,
    max_minutes: int | None = None,
    area_id: str | None = None,
    show_title: str | None = None,
    source: Literal["manual", "mcp", "apple_podcasts", "spotify"] | None = None,
    tag: str | None = None,
    q: str | None = None,
    limit: int = 50,
) -> list[dict[str, Any]]:
    """Search and filter Tempo Libero items (books, courses, movies, series, videos, podcasts,
    games). Supports energy_level, max_minutes, area_id, show_title, source, tag, and query.
    """
    with get_db_session() as db:
        stmt = select(LeisureItem).options(
            joinedload(LeisureItem.area),
            joinedload(LeisureItem.goal),
            joinedload(LeisureItem.linked_task),
        )
        if view == "active":
            stmt = stmt.where(
                LeisureItem.status.in_(
                    [
                        LeisureStatus.TO_CONSUME.value,
                        LeisureStatus.IN_PROGRESS.value,
                        LeisureStatus.PAUSED.value,
                    ]
                )
            )
        elif view == "suggested":
            stmt = stmt.where(LeisureItem.status == LeisureStatus.SUGGESTED.value)
        elif view == "history":
            stmt = stmt.where(
                LeisureItem.status.in_([LeisureStatus.COMPLETED.value, LeisureStatus.DROPPED.value])
            )
        if status is not None:
            stmt = stmt.where(LeisureItem.status == status)
        if category is not None:
            stmt = stmt.where(LeisureItem.category == category)
        if energy_level is not None:
            stmt = stmt.where(LeisureItem.energy_level == energy_level)
        if max_minutes is not None:
            stmt = stmt.where(
                LeisureItem.estimated_minutes.is_not(None),
                LeisureItem.estimated_minutes <= max_minutes,
            )
        area_uuid = parse_uuid(area_id, "area_id")
        if area_uuid is not None:
            stmt = stmt.where(LeisureItem.area_id == area_uuid)
        if source is not None:
            stmt = stmt.where(LeisureItem.source == source)

        is_history_order = view == "history" or status in (
            LeisureStatus.COMPLETED.value,
            LeisureStatus.DROPPED.value,
        )
        if is_history_order:
            stmt = stmt.order_by(
                LeisureItem.completed_at.desc().nulls_last(),
                LeisureItem.updated_at.desc(),
            )
        else:
            stmt = stmt.order_by(LeisureItem.updated_at.desc())

        items = db.scalars(stmt).all()
        norm_show = norm_key(show_title) if show_title and show_title.strip() else ""
        norm_tag = norm_key(tag.lstrip("#")) if tag and tag.strip() else ""
        norm_q = norm_key(q) if q and q.strip() else ""

        filtered: list[LeisureItem] = []
        for it in items:
            tags_l = [str(t).lower() for t in (it.tags or [])]
            if norm_show:
                item_show = norm_key(it.show_title) or norm_key(it.creator)
                if item_show != norm_show:
                    continue
            if norm_tag and norm_tag not in tags_l:
                continue
            if norm_q:
                hit = (
                    norm_q in it.title.lower()
                    or norm_q in (it.show_title or "").lower()
                    or norm_q in (it.creator or "").lower()
                    or norm_q in (it.notes or "").lower()
                    or any(norm_q in t for t in tags_l)
                )
                if not hit:
                    continue
            filtered.append(it)
            if len(filtered) >= max(1, min(limit, 100)):
                break

        return [_serialize_leisure_item(it) for it in filtered]


@mcp_server.tool()
def get_leisure_item(item_id: str) -> dict[str, Any]:
    """Read full details of a single Tempo Libero item by its ID."""
    iid = require_uuid(item_id, "item_id")
    with get_db_session() as db:
        item = db.scalar(
            select(LeisureItem)
            .options(
                joinedload(LeisureItem.area),
                joinedload(LeisureItem.goal),
                joinedload(LeisureItem.linked_task),
            )
            .where(LeisureItem.id == iid)
        )
        if item is None:
            raise ToolError(f"Leisure item not found: {item_id}")
        return _serialize_leisure_item(item)


@mcp_server.tool()
def create_leisure_item(
    title: str,
    category: Literal["book", "movie", "series", "video", "course", "podcast", "game"],
    status: Literal["suggested", "to_consume", "in_progress", "paused", "completed"] = "to_consume",
    creator: str | None = None,
    show_title: str | None = None,
    url: str | None = None,
    energy_level: Literal["low", "medium", "high"] | None = None,
    estimated_minutes: int | None = None,
    progress_note: str | None = None,
    rating: int | None = None,
    notes: str | None = None,
    tags: list[str] | None = None,
    area_id: str | None = None,
    goal_id: str | None = None,
    allow_duplicate: bool = False,
) -> dict[str, Any]:
    """Create a single Tempo Libero item (e.g. a course the user is following from a pasted URL,
    or a podcast episode with show_title). Detects duplicates by URL, title+category, or
    (show_title, title) for podcasts unless allow_duplicate=True.
    """
    check_write_access()
    try:
        payload = LeisureItemCreate(
            title=title,
            category=LeisureCategory(category),
            status=LeisureStatus(status),
            creator=creator,
            show_title=show_title,
            url=url,
            energy_level=energy_level,
            estimated_minutes=estimated_minutes,
            progress_note=progress_note,
            rating=rating,
            notes=notes,
            tags=tags or [],
            area_id=parse_uuid(area_id, "area_id"),
            goal_id=parse_uuid(goal_id, "goal_id"),
        )
    except (ValidationError, ValueError) as exc:
        raise ToolError(f"Invalid leisure item data: {exc}") from exc

    with get_db_session() as db:
        if payload.area_id and db.get(Area, payload.area_id) is None:
            raise ToolError(f"Area not found: {area_id}")
        if payload.goal_id and db.get(Goal, payload.goal_id) is None:
            raise ToolError(f"Goal not found: {goal_id}")

        if not allow_duplicate:
            dup = _find_duplicate_leisure(
                db,
                title=payload.title,
                category=payload.category.value,
                url=payload.url,
                show_title=payload.show_title,
            )
            if dup is not None:
                loaded_dup = db.scalar(
                    select(LeisureItem)
                    .options(
                        joinedload(LeisureItem.area),
                        joinedload(LeisureItem.goal),
                        joinedload(LeisureItem.linked_task),
                    )
                    .where(LeisureItem.id == dup.id)
                )
                return {
                    "created": False,
                    "duplicate_detected": True,
                    "existing_item": _serialize_leisure_item(loaded_dup or dup),
                }

        now = datetime.now(UTC)
        item = LeisureItem(
            title=payload.title,
            category=payload.category.value,
            status=payload.status.value,
            creator=payload.creator,
            show_title=payload.show_title,
            source=LeisureSource.MCP.value,
            url=payload.url,
            energy_level=payload.energy_level,
            estimated_minutes=payload.estimated_minutes,
            progress_note=payload.progress_note,
            rating=payload.rating,
            notes=payload.notes,
            tags=payload.tags,
            area_id=payload.area_id,
            goal_id=payload.goal_id,
            started_at=now if payload.status == LeisureStatus.IN_PROGRESS else None,
            completed_at=now if payload.status == LeisureStatus.COMPLETED else None,
        )
        db.add(item)
        db.commit()
        loaded = db.scalar(
            select(LeisureItem)
            .options(
                joinedload(LeisureItem.area),
                joinedload(LeisureItem.goal),
                joinedload(LeisureItem.linked_task),
            )
            .where(LeisureItem.id == item.id)
        )
        return {
            "created": True,
            "duplicate_detected": False,
            "item": _serialize_leisure_item(loaded or item),
        }


@mcp_server.tool()
def suggest_leisure_items(
    items: list[dict[str, Any]],
) -> dict[str, Any]:
    """Batch-add recommended books, courses, podcasts, or media into Itera's 'Da approvare'
    (suggested) queue so the user can approve or reject them in the UI.
    IMPORTANT: Before calling this tool, if the user did not specify how many items (X) to add,
    ask the user how many recommendations they want first.
    """
    check_write_access()
    if not items:
        raise ToolError("items list cannot be empty")
    if len(items) > 20:
        raise ToolError("At most 20 items can be suggested in a single call")

    created: list[dict[str, Any]] = []
    skipped: list[dict[str, Any]] = []

    with get_db_session() as db:
        existing_rows = db.scalars(select(LeisureItem)).all()
        by_title_cat: dict[tuple[str, str], tuple[str, str]] = {}
        by_url: dict[str, tuple[str, str]] = {}
        by_podcast_show_title: dict[tuple[str, str], tuple[str, str]] = {}
        by_podcast_title_any: dict[str, tuple[str, str]] = {}
        by_podcast_title_no_show: dict[str, tuple[str, str]] = {}
        for row in existing_rows:
            info = (str(row.id), row.status)
            norm_row_title = norm_key(row.title)
            if row.category == LeisureCategory.PODCAST.value:
                ex_show = norm_key(row.show_title) or norm_key(row.creator)
                by_podcast_title_any.setdefault(norm_row_title, info)
                if ex_show:
                    by_podcast_show_title.setdefault((ex_show, norm_row_title), info)
                else:
                    by_podcast_title_no_show.setdefault(norm_row_title, info)
            else:
                t_key = (norm_row_title, row.category)
                by_title_cat.setdefault(t_key, info)
            if row.url:
                u_key = norm_key(row.url).rstrip("/")
                if u_key:
                    by_url.setdefault(u_key, info)

        for raw in items:
            if not isinstance(raw, dict) or not str(raw.get("title") or "").strip():
                skipped.append({"reason": "missing_title", "input": raw})
                continue
            try:
                payload = LeisureItemCreate(
                    title=str(raw["title"]),
                    category=LeisureCategory(str(raw.get("category") or "book")),
                    status=LeisureStatus.SUGGESTED,
                    creator=raw.get("creator"),
                    show_title=raw.get("show_title"),
                    url=raw.get("url"),
                    energy_level=raw.get("energy_level"),
                    estimated_minutes=raw.get("estimated_minutes"),
                    notes=raw.get("notes"),
                    tags=raw.get("tags") or [],
                )
            except (ValidationError, ValueError) as exc:
                skipped.append(
                    {"title": str(raw.get("title") or ""), "reason": f"validation_error:{exc}"}
                )
                continue

            url_key = norm_key(payload.url).rstrip("/") if payload.url else ""
            norm_title = norm_key(payload.title)
            dup_info = by_url.get(url_key) if url_key else None
            if dup_info is None:
                if payload.category == LeisureCategory.PODCAST:
                    in_show = norm_key(payload.show_title) or norm_key(payload.creator)
                    if in_show:
                        dup_info = by_podcast_show_title.get(
                            (in_show, norm_title)
                        ) or by_podcast_title_no_show.get(norm_title)
                    else:
                        dup_info = by_podcast_title_any.get(norm_title)
                else:
                    dup_info = by_title_cat.get((norm_title, payload.category.value))

            if dup_info is not None:
                dup_id, dup_status = dup_info
                skipped.append(
                    {
                        "title": payload.title,
                        "reason": f"already_exists_with_status:{dup_status}",
                        "existing_id": dup_id,
                    }
                )
                continue

            item = LeisureItem(
                title=payload.title,
                category=payload.category.value,
                status=LeisureStatus.SUGGESTED.value,
                creator=payload.creator,
                show_title=payload.show_title,
                source=LeisureSource.MCP.value,
                url=payload.url,
                energy_level=payload.energy_level,
                estimated_minutes=payload.estimated_minutes,
                notes=payload.notes,
                tags=payload.tags,
            )
            db.add(item)
            db.flush()
            new_info = (str(item.id), item.status)
            if payload.category == LeisureCategory.PODCAST:
                in_show = norm_key(payload.show_title) or norm_key(payload.creator)
                by_podcast_title_any[norm_title] = new_info
                if in_show:
                    by_podcast_show_title[(in_show, norm_title)] = new_info
                else:
                    by_podcast_title_no_show[norm_title] = new_info
            else:
                by_title_cat[(norm_title, payload.category.value)] = new_info
            if url_key:
                by_url[url_key] = new_info
            created.append(
                {
                    "id": str(item.id),
                    "title": item.title,
                    "category": item.category,
                    "status": item.status,
                    "creator": item.creator,
                    "show_title": item.show_title,
                    "source": item.source,
                    "tags": list(item.tags or []),
                }
            )
        db.commit()

    return {
        "created_count": len(created),
        "skipped_count": len(skipped),
        "created": created,
        "skipped": skipped,
    }


@mcp_server.tool()
def update_leisure_item(
    item_id: str,
    title: str | None = None,
    category: Literal["book", "movie", "series", "video", "course", "podcast", "game"]
    | None = None,
    status: Literal[
        "suggested", "to_consume", "in_progress", "paused", "completed", "dropped", "rejected"
    ]
    | None = None,
    creator: str | None = None,
    show_title: str | None = None,
    url: str | None = None,
    energy_level: Literal["low", "medium", "high"] | None = None,
    estimated_minutes: int | None = None,
    progress_note: str | None = None,
    rating: int | None = None,
    notes: str | None = None,
    tags: list[str] | None = None,
    area_id: str | None = None,
    goal_id: str | None = None,
    clear_fields: list[str] | None = None,
) -> dict[str, Any]:
    """Partially update a Tempo Libero item (category, status—including approving a 'suggested'
    item via status='to_consume' or rejecting via status='rejected'—show_title, progress, rating,
    notes, tags, area_id, goal_id). Pass field names in clear_fields to clear optional values.
    """
    check_write_access()
    iid = require_uuid(item_id, "item_id")
    to_clear = validate_clear_fields(clear_fields, _LEISURE_CLEARABLE_FIELDS)
    raw_updates: dict[str, Any] = {}
    for k, v in (
        ("title", title),
        ("category", category),
        ("status", status),
        ("creator", creator),
        ("show_title", show_title),
        ("url", url),
        ("energy_level", energy_level),
        ("estimated_minutes", estimated_minutes),
        ("progress_note", progress_note),
        ("rating", rating),
        ("notes", notes),
        ("tags", tags),
    ):
        if v is not None:
            raw_updates[k] = v
    if area_id is not None:
        raw_updates["area_id"] = parse_uuid(area_id, "area_id")
    if goal_id is not None:
        raw_updates["goal_id"] = parse_uuid(goal_id, "goal_id")

    try:
        validated = LeisureItemUpdate(**raw_updates)
    except (ValidationError, ValueError) as exc:
        raise ToolError(f"Invalid leisure update data: {exc}") from exc

    with get_db_session() as db:
        item = db.get(LeisureItem, iid)
        if item is None:
            raise ToolError(f"Leisure item not found: {item_id}")

        fields_set = validated.model_fields_set
        if (
            "area_id" in fields_set
            and validated.area_id is not None
            and db.get(Area, validated.area_id) is None
        ):
            raise ToolError(f"Area not found: {area_id}")
        if (
            "goal_id" in fields_set
            and validated.goal_id is not None
            and db.get(Goal, validated.goal_id) is None
        ):
            raise ToolError(f"Goal not found: {goal_id}")

        if "title" in fields_set and validated.title is not None:
            item.title = validated.title
        if "category" in fields_set and validated.category is not None:
            item.category = validated.category.value

        for fname in (
            "creator",
            "show_title",
            "url",
            "energy_level",
            "estimated_minutes",
            "progress_note",
            "rating",
            "notes",
            "area_id",
            "goal_id",
        ):
            if fname in to_clear:
                setattr(item, fname, None)
            elif fname in fields_set:
                setattr(item, fname, getattr(validated, fname))

        if "tags" in fields_set and validated.tags is not None:
            item.tags = validated.tags
        if "status" in fields_set and validated.status is not None:
            new_status = validated.status.value
            if new_status != item.status:
                now = datetime.now(UTC)
                item.status = new_status
                if new_status == LeisureStatus.IN_PROGRESS.value:
                    if item.started_at is None:
                        item.started_at = now
                    item.completed_at = None
                elif new_status in (LeisureStatus.COMPLETED.value, LeisureStatus.DROPPED.value):
                    item.completed_at = now
                elif new_status == LeisureStatus.PAUSED.value:
                    item.completed_at = None
                else:
                    item.started_at = None
                    item.completed_at = None

        db.commit()
        loaded = db.scalar(
            select(LeisureItem)
            .options(
                joinedload(LeisureItem.area),
                joinedload(LeisureItem.goal),
                joinedload(LeisureItem.linked_task),
            )
            .where(LeisureItem.id == item.id)
        )
        return _serialize_leisure_item(loaded or item)


@mcp_server.tool()
def update_leisure_profile(
    bio_preferences: str | None = None,
    favorite_tags: list[str] | None = None,
    avoid_tags: list[str] | None = None,
) -> dict[str, Any]:
    """Update the user's Tempo Libero taste profile (bio_preferences, favorite_tags, avoid_tags)."""
    check_write_access()
    with get_db_session() as db:
        current = load_leisure_profile(db)
        try:
            payload = LeisureProfileUpdate(
                bio_preferences=(
                    bio_preferences if bio_preferences is not None else current.bio_preferences
                ),
                favorite_tags=(
                    favorite_tags if favorite_tags is not None else current.favorite_tags
                ),
                avoid_tags=avoid_tags if avoid_tags is not None else current.avoid_tags,
            )
        except (ValidationError, ValueError) as exc:
            raise ToolError(f"Invalid leisure profile data: {exc}") from exc
        new_val = {
            "bio_preferences": payload.bio_preferences,
            "favorite_tags": payload.favorite_tags,
            "avoid_tags": payload.avoid_tags,
        }
        set_user_setting(db, LEISURE_PROFILE_KEY, new_val, commit=True)
        return load_leisure_profile(db).model_dump(mode="json")


@mcp_server.tool()
def promote_leisure_to_task(
    item_id: str,
    task_title: str | None = None,
    task_status: Literal["inbox", "active"] = "inbox",
) -> dict[str, Any]:
    """Create a linked GTD task from a Tempo Libero item (e.g. a course or book)."""
    check_write_access()
    iid = require_uuid(item_id, "item_id")
    with get_db_session() as db:
        item = db.get(LeisureItem, iid)
        if item is None:
            raise ToolError(f"Leisure item not found: {item_id}")
        desc_parts = [part for part in (item.notes, item.url) if part]
        task = Task(
            title=(task_title.strip() if task_title and task_title.strip() else item.title)[:500],
            description="\n\n".join(desc_parts) if desc_parts else None,
            status=task_status,
            estimated_minutes=item.estimated_minutes,
            area_id=item.area_id,
            goal_id=item.goal_id,
        )
        db.add(task)
        db.flush()
        log_task_created(db, task, source="mcp")
        item.linked_task_id = task.id
        db.commit()
        loaded_item = db.scalar(
            select(LeisureItem)
            .options(
                joinedload(LeisureItem.area),
                joinedload(LeisureItem.goal),
                joinedload(LeisureItem.linked_task),
            )
            .where(LeisureItem.id == item.id)
        )
        result = {
            "item": _serialize_leisure_item(loaded_item or item),
            "task": load_task_out(db, task).model_dump(mode="json"),
        }
    sync_today_daily_note_safe()
    return result


@mcp_server.tool()
def delete_leisure_item(item_id: str, confirm: bool = False) -> dict[str, Any]:
    """Permanently delete a Tempo Libero item. Requires confirm=True.
    Prefer update_leisure_item(status='dropped' or 'rejected') if you want to keep history
    so the item is not recommended again.
    """
    check_write_access()
    require_confirm(
        confirm,
        f"delete leisure item {item_id}",
        safe_alternative="update_leisure_item(status='dropped')",
    )
    iid = require_uuid(item_id, "item_id")
    with get_db_session() as db:
        item = db.get(LeisureItem, iid)
        if item is None:
            raise ToolError(f"Leisure item not found: {item_id}")
        title = item.title
        db.delete(item)
        db.commit()
        return {"deleted": True, "item_id": str(iid), "title": title}


@mcp_server.tool()
async def sync_spotify_podcasts(
    if_stale: bool = False,
    status_only: bool = False,
) -> dict[str, Any]:
    """Manually sync Spotify podcast listening progress into Tempo Libero, or inspect
    Apple Podcasts / Spotify integration status (when status_only=True).
    """
    if not status_only:
        check_write_access()
    with get_db_session() as db:
        conn = db.scalar(select(MediaConnection).where(MediaConnection.provider == "spotify"))
        if status_only:
            cfg = get_podcast_sync_settings(db)
            return {
                "apple_podcasts": {
                    "enabled": bool(cfg.get("apple_podcasts_enabled", True)),
                    "last_synced_at": cfg.get("last_apple_sync_at"),
                },
                "spotify": {
                    "configured": is_spotify_configured(),
                    "connected": conn is not None,
                    "display_name": conn.display_name if conn else None,
                    "email": conn.email if conn else None,
                    "last_synced_at": (
                        conn.last_synced_at.isoformat() if conn and conn.last_synced_at else None
                    ),
                    "last_sync_status": conn.last_sync_status if conn else None,
                    "last_sync_error": conn.last_sync_error if conn else None,
                },
                "filters": {
                    "lookback_days": cfg.get("lookback_days"),
                    "min_played_seconds": cfg.get("min_played_seconds"),
                    "min_played_pct": cfg.get("min_played_pct"),
                },
            }

        if conn is None:
            if if_stale:
                return {"synced": False, "skipped_fresh": False, "connected": False}
            raise ToolError("Spotify is not connected. Connect Spotify in Itera Settings first.")
        try:
            return await run_spotify_sync(db, if_stale=if_stale)
        except SpotifyServiceError as exc:
            raise ToolError(f"Spotify sync failed: {exc}") from exc


@mcp_server.tool()
async def inspect_url(url: str) -> dict[str, Any]:
    """Safely fetch public HTML/OpenGraph/JSON-LD metadata for a course, book, or video link
    when the chatbot cannot browse the URL directly. Returns title, description, creator,
    suggested_category, estimated_minutes, and tags.
    """
    from app.mcp import server as mcp_srv

    try:
        meta = await mcp_srv.fetch_url_metadata(url)
    except UrlMetadataError as exc:
        return {"ok": False, "url": url, "error": str(exc)}
    return {
        "ok": True,
        "url": meta.url,
        "final_url": meta.final_url,
        "title": meta.title,
        "description": meta.description,
        "creator": meta.creator,
        "site_name": meta.site_name,
        "suggested_category": meta.suggested_category,
        "estimated_minutes": meta.estimated_minutes,
        "tags": meta.tags,
    }
