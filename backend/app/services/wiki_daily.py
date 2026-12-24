from __future__ import annotations

import re
import uuid
from datetime import UTC, date, datetime, time, timedelta
from pathlib import PurePosixPath
from zoneinfo import ZoneInfo

from sqlalchemy import and_, or_, select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.models.calendar import CalendarEventCache
from app.models.task import Task, TaskStatus
from app.models.wiki import ActivityLog, WikiNote
from app.services.activity_logger import log_task_completed, log_task_reopened
from app.services.task_completion import mark_task_done, reopen_task, today_local
from app.services.wiki_storage import (
    DAILY_FOLDER,
    StoredNote,
    WikiStorageBackend,
)

SECTION_ACTIVITIES = "### Attività del giorno"
SECTION_ACTIVITY_LOG = "### Log attività"
SECTION_PERSONAL_NOTES = "### Note personali"

_DAILY_PATH_RE = re.compile(r"^daily/(\d{4}-\d{2}-\d{2})\.md$")
_FENCED_CODE_RE = re.compile(r"```.*?```|~~~.*?~~~", re.DOTALL)
_INLINE_CODE_RE = re.compile(r"`[^`\n]+`")
_WIKILINK_RE = re.compile(r"\[\[([^\[\]|#]+?)(?:#[^\[\]|]+)?(?:\|([^\[\]]+))?\]\]")
_TAG_RE = re.compile(r"(?<![\w#&])#([A-Za-zÀ-ÿ0-9][A-Za-zÀ-ÿ0-9/_-]*)")
_HEADING_H1_RE = re.compile(r"^\s*#\s+(.+?)\s*$", re.MULTILINE)
_HEADING_LINE_RE = re.compile(r"^\s*#{1,6}\s+.*$", re.MULTILINE)
_TASK_CHECKBOX_RE = re.compile(
    r"^\s*-\s*\[([ xX])\]\s+.*<!--\s*task:([0-9a-fA-F-]{36})\s*-->",
    re.MULTILINE,
)


def daily_note_path(target_date: date) -> str:
    return f"{DAILY_FOLDER}/{target_date.isoformat()}.md"


def parse_daily_date_from_path(path: str) -> date | None:
    match = _DAILY_PATH_RE.match(path)
    if not match:
        return None
    try:
        return date.fromisoformat(match.group(1))
    except ValueError:
        return None


def _strip_code(content: str) -> str:
    without_fenced = _FENCED_CODE_RE.sub("", content)
    return _INLINE_CODE_RE.sub("", without_fenced)


def extract_wikilinks(content: str) -> list[str]:
    """Extract unique normalized wikilink targets from Markdown content."""
    cleaned = _strip_code(content)
    seen: set[str] = set()
    result: list[str] = []
    for match in _WIKILINK_RE.finditer(cleaned):
        raw_target = match.group(1).strip()
        if raw_target.endswith(".md"):
            raw_target = raw_target[:-3]
        norm = raw_target.strip("/").lower()
        if norm and norm not in seen:
            seen.add(norm)
            result.append(norm)
    return result


def extract_tags(content: str) -> list[str]:
    """Extract unique lowercase #tags outside code blocks and headings."""
    cleaned = _strip_code(content)
    cleaned = _HEADING_LINE_RE.sub("", cleaned)
    seen: set[str] = set()
    result: list[str] = []
    for match in _TAG_RE.finditer(cleaned):
        tag = match.group(1).strip().lower()
        if tag and tag not in seen:
            seen.add(tag)
            result.append(tag)
    return result


def derive_title(path: str, content: str) -> str:
    """Derive display title for a note."""
    daily_dt = parse_daily_date_from_path(path)
    if daily_dt is not None:
        return daily_dt.isoformat()
    cleaned = _FENCED_CODE_RE.sub("", content)
    match = _HEADING_H1_RE.search(cleaned)
    if match:
        return match.group(1).strip()[:300]
    stem = PurePosixPath(path).stem
    return stem[:300]


def _local_day_bounds_utc(target_date: date) -> tuple[datetime, datetime, ZoneInfo]:
    tz = ZoneInfo(settings.app_timezone)
    start_local = datetime.combine(target_date, time.min, tzinfo=tz)
    end_local = start_local + timedelta(days=1)
    return start_local.astimezone(UTC), end_local.astimezone(UTC), tz


def _format_task_line(task: Task) -> str:
    marker = "x" if task.status == TaskStatus.DONE.value else " "
    return f"- [{marker}] {task.title} <!-- task:{task.id} -->"


def build_activities_section(db: Session, target_date: date) -> str:
    """Build chronological activities section for a daily note."""
    start_utc, end_utc, tz = _local_day_bounds_utc(target_date)

    open_tasks = list(
        db.scalars(
            select(Task).where(
                Task.status.notin_((TaskStatus.DONE.value, TaskStatus.ARCHIVED.value)),
                Task.due_date.is_not(None),
                Task.due_date <= target_date,
            )
        ).all()
    )
    completed_tasks = list(
        db.scalars(
            select(Task).where(
                Task.status == TaskStatus.DONE.value,
                Task.completed_at.is_not(None),
                Task.completed_at >= start_utc,
                Task.completed_at < end_utc,
            )
        ).all()
    )

    tasks_by_id: dict[uuid.UUID, Task] = {}
    for t in open_tasks + completed_tasks:
        tasks_by_id[t.id] = t

    events = list(
        db.scalars(
            select(CalendarEventCache)
            .where(
                and_(
                    CalendarEventCache.start_at < end_utc,
                    CalendarEventCache.end_at > start_utc,
                    or_(
                        CalendarEventCache.status.is_(None),
                        CalendarEventCache.status != "cancelled",
                    ),
                )
            )
            .order_by(CalendarEventCache.is_all_day.desc(), CalendarEventCache.start_at.asc())
        ).all()
    )

    all_day_lines: list[str] = []
    timed_items: list[tuple[time, int, str, str]] = []
    untimed_tasks: list[Task] = []

    for ev in events:
        if ev.is_all_day:
            all_day_lines.append(f"- 📅 Tutto il giorno {ev.title}")
        else:
            ev_start = ev.start_at
            ev_end = ev.end_at
            if ev_start.tzinfo is None:
                ev_start = ev_start.replace(tzinfo=UTC)
            if ev_end.tzinfo is None:
                ev_end = ev_end.replace(tzinfo=UTC)
            local_start = ev_start.astimezone(tz)
            local_end = ev_end.astimezone(tz)
            label = f"- 📅 {local_start.strftime('%H:%M')}–{local_end.strftime('%H:%M')} {ev.title}"
            timed_items.append((local_start.time(), 0, ev.title.lower(), label))

    for task in tasks_by_id.values():
        if task.due_time is not None:
            timed_items.append((task.due_time, 1, task.title.lower(), _format_task_line(task)))
        else:
            untimed_tasks.append(task)

    timed_items.sort(key=lambda item: (item[0], item[1], item[2]))
    untimed_tasks.sort(
        key=lambda t: (
            1 if t.status == TaskStatus.DONE.value else 0,
            t.priority,
            t.due_date or date.max,
            t.created_at,
        )
    )

    lines = all_day_lines + [item[3] for item in timed_items]
    lines.extend(_format_task_line(task) for task in untimed_tasks)

    if not lines:
        return "- Nessuna attività programmata per oggi."
    return "\n".join(lines)


def build_activity_log_section(db: Session, target_date: date) -> str:
    """Build chronological activity log section for a daily note."""
    tz = ZoneInfo(settings.app_timezone)
    rows = list(
        db.scalars(
            select(ActivityLog)
            .where(ActivityLog.event_date == target_date)
            .order_by(ActivityLog.occurred_at.asc())
        ).all()
    )
    if not rows:
        return ""
    lines: list[str] = []
    for row in rows:
        ts = row.occurred_at
        if ts.tzinfo is None:
            ts = ts.replace(tzinfo=UTC)
        local_ts = ts.astimezone(tz)
        lines.append(f"- {local_ts.strftime('%H:%M')} — {row.summary}")
    return "\n".join(lines)


def _parse_h3_sections(content: str) -> tuple[str, list[tuple[str, str]]]:
    """Split Markdown content into preamble and ordered list of (heading, body)."""
    lines = content.splitlines()
    preamble_lines: list[str] = []
    sections: list[tuple[str, str]] = []
    current_heading: str | None = None
    current_body: list[str] = []

    for line in lines:
        if line.startswith("### "):
            if current_heading is not None:
                sections.append((current_heading, "\n".join(current_body).strip("\n")))
            current_heading = line.strip()
            current_body = []
        elif current_heading is None:
            preamble_lines.append(line)
        else:
            current_body.append(line)

    if current_heading is not None:
        sections.append((current_heading, "\n".join(current_body).strip("\n")))

    preamble = "\n".join(preamble_lines).strip("\n")
    return preamble, sections


def merge_daily_note_content(
    existing_content: str | None,
    activities_body: str,
    log_body: str,
) -> str:
    """Merge refreshed dynamic sections while preserving user notes and custom sections."""
    preamble = ""
    personal_body = ""
    extra_sections: list[tuple[str, str]] = []

    if existing_content:
        preamble, sections = _parse_h3_sections(existing_content)
        managed = {SECTION_ACTIVITIES, SECTION_ACTIVITY_LOG, SECTION_PERSONAL_NOTES}
        for heading, body in sections:
            if heading == SECTION_PERSONAL_NOTES:
                personal_body = body
            elif heading not in managed:
                extra_sections.append((heading, body))

    parts: list[str] = []
    if preamble:
        parts.append(preamble)

    activities_clean = activities_body.strip()
    log_clean = log_body.strip()
    parts.append(
        f"{SECTION_ACTIVITIES}\n{activities_clean}" if activities_clean else SECTION_ACTIVITIES
    )
    parts.append(f"{SECTION_ACTIVITY_LOG}\n{log_clean}" if log_clean else SECTION_ACTIVITY_LOG)
    parts.append(
        f"{SECTION_PERSONAL_NOTES}\n{personal_body}"
        if personal_body
        else f"{SECTION_PERSONAL_NOTES}\n"
    )

    for heading, body in extra_sections:
        parts.append(f"{heading}\n{body}" if body else heading)

    return "\n\n".join(parts).rstrip("\n") + "\n"


def extract_task_checkbox_states(content: str) -> dict[uuid.UUID, bool]:
    """Extract task checkbox states from lines annotated with <!-- task:<uuid> -->."""
    states: dict[uuid.UUID, bool] = {}
    for match in _TASK_CHECKBOX_RE.finditer(content):
        marker, raw_id = match.group(1), match.group(2)
        try:
            task_id = uuid.UUID(raw_id)
        except ValueError:
            continue
        states[task_id] = marker.lower() == "x"
    return states


def apply_daily_task_toggles(
    db: Session,
    content: str,
    reference_date: date,
) -> list[uuid.UUID]:
    """Apply checkbox toggles from daily note markdown back to tasks in the DB."""
    states = extract_task_checkbox_states(content)
    toggled_ids: list[uuid.UUID] = []
    for task_id, is_checked in states.items():
        task = db.get(Task, task_id)
        if task is None:
            continue
        if is_checked and task.status != TaskStatus.DONE.value:
            mark_task_done(db, task, reference_date=reference_date)
            log_task_completed(db, task, source="wiki")
            toggled_ids.append(task.id)
        elif not is_checked and task.status == TaskStatus.DONE.value:
            reopen_task(db, task)
            log_task_reopened(db, task, source="wiki")
            toggled_ids.append(task.id)
    if toggled_ids:
        db.flush()
    return toggled_ids


def upsert_wiki_note_index(db: Session, stored: StoredNote) -> WikiNote:
    """Create or update the WikiNote metadata index row for a stored Markdown note."""
    daily_dt = parse_daily_date_from_path(stored.path)
    title = derive_title(stored.path, stored.content)
    wikilinks = extract_wikilinks(stored.content)
    tags = extract_tags(stored.content)

    note = db.scalar(select(WikiNote).where(WikiNote.path == stored.path))
    if note is None:
        note = WikiNote(
            path=stored.path,
            title=title,
            etag=stored.etag,
            wikilinks=wikilinks,
            tags=tags,
            is_daily=daily_dt is not None,
            daily_date=daily_dt,
            updated_at=stored.updated_at,
        )
        db.add(note)
    else:
        note.title = title
        note.etag = stored.etag
        note.wikilinks = wikilinks
        note.tags = tags
        note.is_daily = daily_dt is not None
        note.daily_date = daily_dt
        note.updated_at = stored.updated_at
    db.flush()
    return note


def sync_daily_note(
    db: Session,
    storage: WikiStorageBackend,
    target_date: date | None = None,
    *,
    preserve_from_content: str | None = None,
) -> tuple[WikiNote, StoredNote]:
    """Refresh dynamic sections of today's daily note (past daily notes remain frozen)."""
    today = today_local()
    resolved_date = target_date or today
    path = daily_note_path(resolved_date)

    if not storage.folder_exists(DAILY_FOLDER):
        storage.create_folder(DAILY_FOLDER)

    exists = storage.note_exists(path)
    existing_stored = storage.read_note(path) if exists else None

    if exists and resolved_date < today:
        assert existing_stored is not None
        note = upsert_wiki_note_index(db, existing_stored)
        return note, existing_stored

    activities_body = build_activities_section(db, resolved_date)
    log_body = build_activity_log_section(db, resolved_date)
    base_content = (
        preserve_from_content
        if preserve_from_content is not None
        else (existing_stored.content if existing_stored is not None else None)
    )
    merged = merge_daily_note_content(base_content, activities_body, log_body)

    if existing_stored is None:
        stored = storage.create_note(path, merged)
    elif existing_stored.content != merged:
        stored = storage.write_note(path, merged, expected_etag=None)
    else:
        stored = existing_stored

    note = upsert_wiki_note_index(db, stored)
    return note, stored


def ensure_daily_note(
    db: Session,
    storage: WikiStorageBackend,
    target_date: date | None = None,
) -> tuple[WikiNote, StoredNote]:
    """Ensure the daily note exists and sync it if it corresponds to today."""
    today = today_local()
    resolved_date = target_date or today
    path = daily_note_path(resolved_date)

    if not storage.folder_exists(DAILY_FOLDER):
        storage.create_folder(DAILY_FOLDER)

    if not storage.note_exists(path) or resolved_date == today:
        return sync_daily_note(db, storage, resolved_date)

    stored = storage.read_note(path)
    note = upsert_wiki_note_index(db, stored)
    return note, stored


def rewrite_wikilinks_in_content(content: str, old_path: str, new_path: str) -> str:
    """Update [[wikilink]] targets referencing old_path to point to new_path."""
    old_no_ext = old_path[:-3] if old_path.endswith(".md") else old_path
    new_no_ext = new_path[:-3] if new_path.endswith(".md") else new_path
    old_stem = PurePosixPath(old_no_ext).name
    new_stem = PurePosixPath(new_no_ext).name

    old_no_ext_lower = old_no_ext.lower()
    old_stem_lower = old_stem.lower()

    def _replace(match: re.Match[str]) -> str:
        raw = match.group(0)
        target = match.group(1).strip()
        alias = match.group(2)
        target_clean = target[:-3] if target.endswith(".md") else target
        target_lower = target_clean.strip("/").lower()

        if target_lower == old_no_ext_lower:
            updated_target = new_no_ext
        elif target_lower == old_stem_lower:
            updated_target = new_stem if "/" not in new_no_ext else new_no_ext
        else:
            return raw

        heading_part = ""
        inner = raw[2:-2]
        before_alias = inner.split("|", 1)[0] if "|" in inner else inner
        if "#" in before_alias:
            heading_part = "#" + before_alias.split("#", 1)[1]

        if alias is not None:
            return f"[[{updated_target}{heading_part}|{alias}]]"
        return f"[[{updated_target}{heading_part}]]"

    return _WIKILINK_RE.sub(_replace, content)
