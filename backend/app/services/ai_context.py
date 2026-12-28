from datetime import UTC, datetime, time
from typing import Any
from zoneinfo import ZoneInfo

from sqlalchemy import and_, not_, select
from sqlalchemy.orm import Session, joinedload

from app.core.config import settings
from app.models.annual_plan import AnnualPlan
from app.models.calendar import CalendarConnection, CalendarEventCache
from app.models.goal import Goal
from app.models.habit import (
    Habit,
    HabitCadence,
    HabitDirection,
    HabitMetricType,
    HabitStatus,
)
from app.models.leisure import LeisureCategory, LeisureItem, LeisureSource, LeisureStatus
from app.models.task import Task, TaskStatus
from app.models.weekly_review import WeeklyReview
from app.schemas.habit import HabitOut
from app.schemas.leisure import LeisureProfileOut, normalize_tags
from app.services.calendar import compute_free_slots
from app.services.habits import build_habits_out
from app.services.user_settings import get_user_setting

LEISURE_PROFILE_KEY = "leisure_profile"
_AUTO_SYNCED_SOURCES = (LeisureSource.APPLE_PODCASTS.value, LeisureSource.SPOTIFY.value)
_MIN_UTC = datetime.min.replace(tzinfo=UTC)


def _ensure_utc(dt: datetime | None) -> datetime | None:
    if dt is None:
        return None
    if dt.tzinfo is None:
        return dt.replace(tzinfo=UTC)
    return dt.astimezone(UTC)


def _item_last_played_at(item: LeisureItem) -> datetime | None:
    dt = _ensure_utc(item.completed_at) or _ensure_utc(item.started_at)
    if dt is None and isinstance(item.external_metadata, dict):
        raw_played = item.external_metadata.get("last_played_at")
        if isinstance(raw_played, str) and raw_played.strip():
            try:
                dt = _ensure_utc(datetime.fromisoformat(raw_played.replace("Z", "+00:00")))
            except ValueError:
                dt = None
    if dt is not None:
        return dt
    if item.status == LeisureStatus.TO_CONSUME.value:
        return None
    return _ensure_utc(item.updated_at)


def _completed_sort_key(item: LeisureItem) -> tuple[bool, datetime, datetime, datetime]:
    completed_dt = _ensure_utc(item.completed_at)
    updated_dt = _ensure_utc(item.updated_at) or _MIN_UTC
    created_dt = _ensure_utc(item.created_at) or _MIN_UTC
    return (completed_dt is not None, completed_dt or _MIN_UTC, updated_dt, created_dt)


def _build_podcast_summary_lines(db: Session) -> list[str]:
    podcast_items = db.scalars(
        select(LeisureItem).where(
            LeisureItem.category == LeisureCategory.PODCAST.value,
            LeisureItem.status.not_in(
                [LeisureStatus.REJECTED.value, LeisureStatus.SUGGESTED.value]
            ),
        )
    ).all()
    if not podcast_items:
        return []

    buckets: dict[str, dict[str, Any]] = {}
    for item in podcast_items:
        raw_show = (item.show_title or "").strip() or (item.creator or "").strip()
        if not raw_show:
            continue
        key = " ".join(raw_show.lower().split())
        played_dt = _item_last_played_at(item)
        bucket = buckets.get(key)
        if bucket is None:
            bucket = {
                "show_title": raw_show,
                "from_show_title": bool((item.show_title or "").strip()),
                "completed_count": 0,
                "in_progress_count": 0,
                "ratings": [],
                "last_played_dt": played_dt,
            }
            buckets[key] = bucket
        else:
            if not bucket["from_show_title"] and (item.show_title or "").strip():
                bucket["show_title"] = (item.show_title or "").strip()
                bucket["from_show_title"] = True
            if played_dt is not None and (
                bucket["last_played_dt"] is None or played_dt > bucket["last_played_dt"]
            ):
                bucket["last_played_dt"] = played_dt

        if item.status == LeisureStatus.COMPLETED.value:
            bucket["completed_count"] += 1
        elif item.status == LeisureStatus.IN_PROGRESS.value:
            bucket["in_progress_count"] += 1
        if item.rating is not None:
            bucket["ratings"].append(item.rating)

    sorted_shows = list(buckets.values())
    sorted_shows.sort(key=lambda b: b["show_title"].lower())
    sorted_shows.sort(
        key=lambda b: (
            b["last_played_dt"] is not None,
            b["last_played_dt"] or _MIN_UTC,
            b["completed_count"] + b["in_progress_count"],
        ),
        reverse=True,
    )

    lines: list[str] = ["\n### Podcast Seguiti & Ascoltati (riepilogo)"]
    for show in sorted_shows[:10]:
        stats = [f"{show['completed_count']} completati"]
        if show["in_progress_count"]:
            stats.append(f"{show['in_progress_count']} in corso")
        if show["ratings"]:
            avg = round(sum(show["ratings"]) / len(show["ratings"]), 1)
            stats.append(f"media {avg}★")
        lines.append(f"- {show['show_title']}: {', '.join(stats)}")

    recent_eps = [
        it
        for it in podcast_items
        if it.status in (LeisureStatus.COMPLETED.value, LeisureStatus.IN_PROGRESS.value)
    ]
    recent_eps.sort(
        key=lambda it: (
            _item_last_played_at(it) is not None,
            _item_last_played_at(it) or _MIN_UTC,
        ),
        reverse=True,
    )
    if recent_eps:
        lines.append("Episodi recenti:")
        for ep in recent_eps[:5]:
            st = "in corso" if ep.status == LeisureStatus.IN_PROGRESS.value else "completato"
            show_lbl = f"[{ep.show_title}] " if ep.show_title else ""
            rating_lbl = f" {ep.rating}★" if ep.rating is not None else ""
            lines.append(f"- [{st}] {show_lbl}{ep.title}{rating_lbl}")

    return lines


def load_leisure_profile(db: Session) -> LeisureProfileOut:
    """Load and normalize the user's leisure taste profile from AppSetting."""
    raw = get_user_setting(db, LEISURE_PROFILE_KEY) or {}
    bio = str(raw.get("bio_preferences") or "").strip()
    raw_fav = raw.get("favorite_tags")
    raw_avoid = raw.get("avoid_tags")
    fav = normalize_tags(raw_fav if isinstance(raw_fav, list) else [])
    avoid = normalize_tags(raw_avoid if isinstance(raw_avoid, list) else [])
    return LeisureProfileOut(bio_preferences=bio, favorite_tags=fav, avoid_tags=avoid)


def build_leisure_context(
    db: Session,
    *,
    max_backlog: int = 25,
    max_history: int = 20,
    categories: list[LeisureCategory] | None = None,
) -> str:
    """Build a structured snapshot of leisure profile, active/backlog items, and history."""
    profile = load_leisure_profile(db)
    category_values = [c.value for c in categories] if categories else None

    in_progress_stmt = select(LeisureItem).where(
        LeisureItem.status == LeisureStatus.IN_PROGRESS.value
    )
    paused_stmt = select(LeisureItem).where(LeisureItem.status == LeisureStatus.PAUSED.value)
    backlog_stmt = select(LeisureItem).where(LeisureItem.status == LeisureStatus.TO_CONSUME.value)
    if category_values:
        in_progress_stmt = in_progress_stmt.where(LeisureItem.category.in_(category_values))
        paused_stmt = paused_stmt.where(LeisureItem.category.in_(category_values))
        backlog_stmt = backlog_stmt.where(LeisureItem.category.in_(category_values))

    in_progress = db.scalars(
        in_progress_stmt.order_by(
            LeisureItem.updated_at.desc(), LeisureItem.created_at.desc()
        ).limit(max_backlog)
    ).all()

    paused = db.scalars(
        paused_stmt.order_by(LeisureItem.updated_at.desc(), LeisureItem.created_at.desc()).limit(
            max_backlog
        )
    ).all()

    backlog = db.scalars(
        backlog_stmt.order_by(LeisureItem.updated_at.desc(), LeisureItem.created_at.desc()).limit(
            max_backlog
        )
    ).all()

    is_podcast_only = category_values == [LeisureCategory.PODCAST.value]
    include_podcast_summary = category_values is None or (
        LeisureCategory.PODCAST.value in category_values
    )

    history_statuses = [LeisureStatus.COMPLETED.value, LeisureStatus.DROPPED.value]
    if is_podcast_only:
        history = list(
            db.scalars(
                select(LeisureItem)
                .where(
                    LeisureItem.status.in_(history_statuses),
                    LeisureItem.category == LeisureCategory.PODCAST.value,
                )
                .order_by(
                    LeisureItem.completed_at.desc().nulls_last(),
                    LeisureItem.updated_at.desc(),
                )
                .limit(max_history)
            ).all()
        )
    else:
        auto_unrated_podcast_expr = and_(
            LeisureItem.category == LeisureCategory.PODCAST.value,
            LeisureItem.source.in_(_AUTO_SYNCED_SOURCES),
            LeisureItem.rating.is_(None),
        )
        primary_history = list(
            db.scalars(
                select(LeisureItem)
                .where(
                    LeisureItem.status.in_(history_statuses),
                    not_(auto_unrated_podcast_expr),
                )
                .order_by(
                    LeisureItem.completed_at.desc().nulls_last(),
                    LeisureItem.updated_at.desc(),
                )
                .limit(max_history)
            ).all()
        )
        remaining = max_history - len(primary_history)
        if remaining > 0 and include_podcast_summary:
            filler_podcasts = list(
                db.scalars(
                    select(LeisureItem)
                    .where(
                        LeisureItem.status.in_(history_statuses),
                        auto_unrated_podcast_expr,
                    )
                    .order_by(
                        LeisureItem.completed_at.desc().nulls_last(),
                        LeisureItem.updated_at.desc(),
                    )
                    .limit(remaining)
                ).all()
            )
            history = sorted(
                primary_history + filler_podcasts,
                key=_completed_sort_key,
                reverse=True,
            )
        else:
            history = primary_history

    suggested_stmt = select(LeisureItem).where(LeisureItem.status == LeisureStatus.SUGGESTED.value)
    rejected_stmt = select(LeisureItem).where(LeisureItem.status == LeisureStatus.REJECTED.value)
    if category_values:
        suggested_stmt = suggested_stmt.where(LeisureItem.category.in_(category_values))
        rejected_stmt = rejected_stmt.where(LeisureItem.category.in_(category_values))

    suggested = db.scalars(
        suggested_stmt.order_by(LeisureItem.created_at.desc()).limit(max_backlog)
    ).all()
    rejected = db.scalars(
        rejected_stmt.order_by(LeisureItem.updated_at.desc()).limit(max_history)
    ).all()

    def _fmt_active(item: LeisureItem) -> str:
        show_prefix = f"[{item.show_title}] " if item.show_title else ""
        parts = [f"- [leisure_id:{item.id}] ({item.category}) {show_prefix}{item.title}"]
        if item.creator:
            parts.append(f"di {item.creator}")
        if item.progress_note:
            parts.append(f"[progresso: {item.progress_note}]")
        if item.energy_level:
            parts.append(f"energia:{item.energy_level}")
        if item.estimated_minutes:
            parts.append(f"(~{item.estimated_minutes}m)")
        if item.tags:
            parts.append(f"tags:[{', '.join(item.tags)}]")
        if item.notes:
            snippet = item.notes.replace("\n", " ")[:120]
            parts.append(f"note: {snippet}")
        return " ".join(parts)

    def _fmt_history(item: LeisureItem) -> str:
        status_label = (
            "completato" if item.status == LeisureStatus.COMPLETED.value else "abbandonato"
        )
        show_prefix = f"[{item.show_title}] " if item.show_title else ""
        parts = [f"- [{status_label}] ({item.category}) {show_prefix}{item.title}"]
        if item.creator:
            parts.append(f"di {item.creator}")
        if item.rating is not None:
            parts.append(f"{item.rating}★")
        if item.tags:
            parts.append(f"tags:[{', '.join(item.tags)}]")
        if item.notes:
            snippet = item.notes.replace("\n", " ")[:140]
            parts.append(f"note: {snippet}")
        return " ".join(parts)

    fav_str = ", ".join(profile.favorite_tags) if profile.favorite_tags else "Nessuno"
    avoid_str = ", ".join(profile.avoid_tags) if profile.avoid_tags else "Nessuno"
    lines: list[str] = ["### Profilo Gusti & Preferenze"]
    lines.append(
        f"- Preferenze: {profile.bio_preferences if profile.bio_preferences else 'Non specificato'}"
    )
    lines.append(f"- Tag preferiti: {fav_str}")
    lines.append(f"- Tag da evitare: {avoid_str}")

    if include_podcast_summary:
        lines.extend(_build_podcast_summary_lines(db))

    lines.append(f"\n### In Corso ({len(in_progress)})")
    lines.extend(_fmt_active(it) for it in in_progress)
    if not in_progress:
        lines.append("- Nessuno")

    if paused:
        lines.append(f"\n### In Pausa ({len(paused)})")
        lines.extend(_fmt_active(it) for it in paused)

    lines.append(f"\n### Backlog Tempo Libero ({len(backlog)})")
    lines.extend(_fmt_active(it) for it in backlog)
    if not backlog:
        lines.append("- Vuoto")

    lines.append(f"\n### Storico Tempo Libero ({len(history)})")
    lines.extend(_fmt_history(it) for it in history)
    if not history:
        lines.append("- Nessuno")

    if suggested:
        lines.append(f"\n### Proposte Da Approvare ({len(suggested)})")
        lines.extend(_fmt_active(it) for it in suggested)

    if rejected:
        lines.append(f"\n### Scartati in precedenza ({len(rejected)})")
        for it in rejected:
            creator_part = f" di {it.creator}" if it.creator else ""
            lines.append(f"- ({it.category}) {it.title}{creator_part}")

    return "\n".join(lines)


def _get_work_prefs(db: Session) -> tuple[str, int, int]:
    val = get_user_setting(db, "ai_settings") or {}
    tz_name = str(val.get("timezone") or settings.app_timezone)
    work_start = int(val.get("work_start_hour", 8))
    work_end = int(val.get("work_end_hour", 20))
    return tz_name, work_start, work_end


def _fmt_habit_number(val: float) -> str:
    return str(int(val)) if float(val).is_integer() else str(round(val, 1))


def _fmt_habit_line(h: HabitOut) -> str:
    cadence_lbl = {
        HabitCadence.DAILY: "giornaliera",
        HabitCadence.WEEKDAYS: "giorni feriali/specifici",
        HabitCadence.WEEKLY: "settimanale",
    }.get(h.cadence_type, h.cadence_type.value)
    dir_lbl = "limite" if h.direction == HabitDirection.AT_MOST else "obiettivo"

    period_lbl = "settimana" if h.cadence_type == HabitCadence.WEEKLY else "oggi"
    status_it = {
        "completed": "completata",
        "partial": "parziale",
        "pending": "in attesa",
        "missed": "mancata",
        "exceeded": "superato",
        "frozen": "frozen",
        "paused": "in pausa",
        "rest": "riposo",
        "in_progress": "in corso",
        "on_track": "in linea",
        "future": "futura",
    }.get(h.current_period_status, h.current_period_status)

    unit_suffix = f" {h.unit}" if h.unit else ""
    if h.direction == HabitDirection.AT_MOST:
        progress_str = (
            f"{period_lbl}: {_fmt_habit_number(h.current_period_value)}/"
            f"{_fmt_habit_number(h.current_period_target)}{unit_suffix} (limite)"
        )
    elif h.metric_type == HabitMetricType.BOOLEAN:
        progress_str = f"{period_lbl}: {status_it}"
    else:
        progress_str = (
            f"{period_lbl}: {_fmt_habit_number(h.current_period_value)}/"
            f"{_fmt_habit_number(h.current_period_target)}{unit_suffix}"
        )

    streak_unit_lbl = "g" if h.streak_unit == "days" else " sett."
    parts = [
        f"- {h.title} ({cadence_lbl}, {dir_lbl})",
        progress_str,
        f"streak: {h.current_streak}{streak_unit_lbl}",
    ]
    if h.can_freeze_previous_period:
        parts.append("[streak a rischio - recuperabile con freeze]")
    if h.linked_project_name:
        parts.append(f"[Progetto: {h.linked_project_name}]")
    if h.goal_title:
        parts.append(f"[Obiettivo: {h.goal_title}]")
    return " | ".join(parts[:3]) + (" " + " ".join(parts[3:]) if len(parts) > 3 else "")


def build_gtd_context(
    db: Session,
    *,
    include_leisure: bool = True,
    include_habits: bool = True,
) -> str:
    """Build a concise, structured snapshot of tasks, goals, calendar, habits, and latest review."""
    tz_name, work_start, work_end = _get_work_prefs(db)
    tz = ZoneInfo(tz_name)
    now_local = datetime.now(tz)
    today = now_local.date()

    lines: list[str] = [
        f"Data e ora attuali ({tz_name}): {now_local.strftime('%Y-%m-%d %H:%M')}",
        "",
    ]

    # 1. Tasks (overdue, today, inbox, waiting_for)
    tasks = db.scalars(
        select(Task)
        .options(
            joinedload(Task.area),
            joinedload(Task.project),
            joinedload(Task.goal),
            joinedload(Task.habit),
        )
        .where(
            Task.status.in_(
                [
                    TaskStatus.INBOX.value,
                    TaskStatus.ACTIVE.value,
                    TaskStatus.WAITING_FOR.value,
                ]
            )
        )
        .order_by(Task.priority.asc(), Task.due_date.asc().nulls_last(), Task.created_at.desc())
        .limit(60)
    ).all()

    overdue = [
        t for t in tasks if t.status in {"inbox", "active"} and t.due_date and t.due_date < today
    ]
    due_today = [t for t in tasks if t.status in {"inbox", "active"} and t.due_date == today]
    inbox = [t for t in tasks if t.status == "inbox" and not t.due_date]
    waiting = [t for t in tasks if t.status == "waiting_for"]

    def _fmt_task(t: Task) -> str:
        parts = [f"- [id:{t.id}] P{t.priority} {t.title}"]
        if t.estimated_minutes:
            parts.append(f"(~{t.estimated_minutes}m)")
        if t.due_date:
            parts.append(f"scad:{t.due_date.isoformat()}")
        if t.area:
            parts.append(f"#{t.area.name}")
        if t.goal:
            parts.append(f"[Obiettivo: {t.goal.title}]")
        if t.habit:
            parts.append(f"[Abitudine: {t.habit.title}]")
        if t.postpone_count > 0:
            parts.append(f"(rimandato {t.postpone_count}x)")
        return " ".join(parts)

    lines.append(f"## Task Scaduti ({len(overdue)})")
    lines.extend(_fmt_task(t) for t in overdue[:12])
    if not overdue:
        lines.append("- Nessuno")

    lines.append(f"\n## Task di Oggi ({len(due_today)})")
    lines.extend(_fmt_task(t) for t in due_today[:15])
    if not due_today:
        lines.append("- Nessuno")

    lines.append(f"\n## Inbox ({len(inbox)})")
    lines.extend(_fmt_task(t) for t in inbox[:10])
    if not inbox:
        lines.append("- Vuota")

    if waiting:
        lines.append(f"\n## In Attesa ({len(waiting)})")
        lines.extend(_fmt_task(t) for t in waiting[:8])

    # 2. Annual Goals
    goals = db.scalars(
        select(Goal)
        .join(AnnualPlan)
        .options(joinedload(Goal.quarter), joinedload(Goal.area))
        .where(AnnualPlan.year == today.year, Goal.status == "active")
        .order_by(Goal.priority_order.asc())
        .limit(12)
    ).all()
    lines.append(f"\n## Obiettivi Attivi {today.year} ({len(goals)})")
    for g in goals:
        q_str = f"Q{g.quarter.quarter_number}" if g.quarter else "Annuale"
        prog = ""
        if g.target_value:
            prog = f" ({g.current_value}/{g.target_value} {g.unit or ''})".strip()
        lines.append(f"- [{q_str} | {g.goal_type}] {g.title}{prog}")
    if not goals:
        lines.append("- Nessun obiettivo attivo")

    # 3. Calendar today + free slots
    conn = db.scalar(select(CalendarConnection).where(CalendarConnection.provider == "google"))
    if conn is not None:
        day_start = datetime.combine(today, time.min, tzinfo=tz).astimezone(UTC)
        day_end = datetime.combine(today, time.max, tzinfo=tz).astimezone(UTC)
        events = db.scalars(
            select(CalendarEventCache)
            .where(
                CalendarEventCache.connection_id == conn.id,
                CalendarEventCache.end_at > day_start,
                CalendarEventCache.start_at < day_end,
            )
            .order_by(CalendarEventCache.start_at.asc())
        ).all()
        free_slots = compute_free_slots(
            events,
            today,
            today,
            tz_name=tz_name,
            work_start_hour=work_start,
            work_end_hour=work_end,
        )
        lines.append(f"\n## Google Calendar Oggi ({len(events)} eventi)")
        for ev in events:
            st_raw = ev.start_at.replace(tzinfo=UTC) if ev.start_at.tzinfo is None else ev.start_at
            en_raw = ev.end_at.replace(tzinfo=UTC) if ev.end_at.tzinfo is None else ev.end_at
            st = st_raw.astimezone(tz)
            en = en_raw.astimezone(tz)
            if ev.is_all_day:
                lines.append(f"- [Tutto il giorno] {ev.title}")
            else:
                lines.append(f"- {st.strftime('%H:%M')}-{en.strftime('%H:%M')}: {ev.title}")
        lines.append("## Slot Liberi Oggi")
        for s in free_slots:
            start_s = s.start_at.strftime("%H:%M")
            end_s = s.end_at.strftime("%H:%M")
            lines.append(f"- {start_s}-{end_s} ({s.duration_minutes}m)")
    else:
        lines.append("\n## Google Calendar: Non collegato")

    # 4. Latest Weekly Review
    last_review = db.scalar(
        select(WeeklyReview).order_by(WeeklyReview.week_start_date.desc()).limit(1)
    )
    if last_review is not None:
        week_str = last_review.week_start_date.isoformat()
        lines.append(
            f"\n## Ultima Weekly Review (settimana {week_str}, stato: {last_review.status})"
        )
        if last_review.weekly_goals:
            goals_txt = "; ".join(
                f"{'[x]' if g.get('completed') else '[ ]'} {g.get('text', '')}"
                + (f" (Nota: {g['notes']})" if g.get("notes") else "")
                for g in last_review.weekly_goals[:5]
            )
            lines.append(f"- Obiettivi settimana: {goals_txt}")

    # 5. Active Habits
    if include_habits:
        active_habits = db.scalars(
            select(Habit)
            .options(
                joinedload(Habit.area),
                joinedload(Habit.goal),
                joinedload(Habit.linked_project),
            )
            .where(Habit.status == HabitStatus.ACTIVE.value)
            .order_by(Habit.sort_order.asc(), Habit.created_at.asc())
            .limit(20)
        ).all()
        habits_out = build_habits_out(db, active_habits, reference_date=today)
        lines.append(f"\n## Abitudini Attive ({len(habits_out)})")
        if habits_out:
            lines.extend(_fmt_habit_line(h) for h in habits_out)
        else:
            lines.append("- Nessuna abitudine attiva")

    # 6. Tempo libero & Interessi
    if include_leisure:
        leisure_snapshot = build_leisure_context(db, max_backlog=10, max_history=8)
        lines.append(f"\n## Tempo libero & Interessi\n{leisure_snapshot}")

    return "\n".join(lines)
