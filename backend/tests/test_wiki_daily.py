from __future__ import annotations

from datetime import UTC, date, datetime, time, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

from sqlalchemy.orm import Session

from app.core.config import settings
from app.models.calendar import CalendarConnection, CalendarEventCache
from app.models.task import Task, TaskStatus
from app.models.wiki import ActivityLog
from app.services.task_completion import today_local
from app.services.wiki_daily import (
    SECTION_ACTIVITIES,
    SECTION_ACTIVITY_LOG,
    SECTION_PERSONAL_NOTES,
    apply_daily_task_toggles,
    build_activities_section,
    build_activity_log_section,
    daily_note_path,
    derive_title,
    ensure_daily_note,
    extract_tags,
    extract_task_checkbox_states,
    extract_wikilinks,
    merge_daily_note_content,
    parse_daily_date_from_path,
    rewrite_wikilinks_in_content,
    sync_daily_note,
)
from app.services.wiki_storage import LocalWikiStorage


def test_daily_path_and_parsing() -> None:
    d = date(2026, 12, 22)
    assert daily_note_path(d) == "daily/2026-12-22.md"
    assert parse_daily_date_from_path("daily/2026-12-22.md") == d
    assert parse_daily_date_from_path("daily/notes.md") is None
    assert parse_daily_date_from_path("other/2026-12-22.md") is None


def test_extract_wikilinks_and_tags_ignore_code_and_headings() -> None:
    content = """# Titolo #NonTagInHeading

Collego [[Progetto Alpha]], [[docs/Beta|Beta Alias]] e [[progetto alpha]].
Inline code `[[Ignored]] #ignored`.

```markdown
[[CodeBlockLink]]
#codeblocktag
```

Tags reali: #gtd #lavoro/q4 #priorità_1.
"""
    assert extract_wikilinks(content) == ["progetto alpha", "docs/beta"]
    assert extract_tags(content) == ["gtd", "lavoro/q4", "priorità_1"]
    assert derive_title("notes/foo.md", content) == "Titolo #NonTagInHeading"
    assert derive_title("notes/bar.md", "Solo testo senza H1") == "bar"
    assert derive_title("daily/2026-12-22.md", "# Altro") == "2026-12-22"


def test_build_activities_and_log_sections(db_session: Session) -> None:
    today = today_local()
    tz = ZoneInfo(settings.app_timezone)

    conn = CalendarConnection(
        provider="google",
        email="user@example.com",
        encrypted_access_token="tok",
    )
    db_session.add(conn)
    db_session.flush()

    all_day_start = datetime.combine(today, time.min, tzinfo=tz).astimezone(UTC)
    all_day_end = all_day_start + timedelta(days=1)
    timed_start = datetime.combine(today, time(10, 0), tzinfo=tz).astimezone(UTC)
    timed_end = datetime.combine(today, time(11, 0), tzinfo=tz).astimezone(UTC)

    db_session.add_all(
        [
            CalendarEventCache(
                connection_id=conn.id,
                external_event_id="ev-allday",
                calendar_id="primary",
                title="Conferenza",
                start_at=all_day_start,
                end_at=all_day_end,
                is_all_day=True,
                status="confirmed",
            ),
            CalendarEventCache(
                connection_id=conn.id,
                external_event_id="ev-timed",
                calendar_id="primary",
                title="Standup",
                start_at=timed_start,
                end_at=timed_end,
                is_all_day=False,
                status="confirmed",
            ),
            CalendarEventCache(
                connection_id=conn.id,
                external_event_id="ev-cancelled",
                calendar_id="primary",
                title="Annullato",
                start_at=timed_start,
                end_at=timed_end,
                is_all_day=False,
                status="cancelled",
            ),
        ]
    )

    t_timed = Task(
        title="Chiamare cliente",
        status=TaskStatus.ACTIVE.value,
        priority=2,
        due_date=today,
        due_time=time(9, 30),
    )
    t_overdue = Task(
        title="Task arretrato",
        status=TaskStatus.ACTIVE.value,
        priority=1,
        due_date=today - timedelta(days=1),
    )
    t_done_today = Task(
        title="Fatto oggi",
        status=TaskStatus.DONE.value,
        priority=3,
        due_date=today,
        completed_at=datetime.combine(today, time(8, 15), tzinfo=tz).astimezone(UTC),
    )
    db_session.add_all([t_timed, t_overdue, t_done_today])

    db_session.add(
        ActivityLog(
            event_date=today,
            occurred_at=datetime.combine(today, time(8, 15), tzinfo=tz).astimezone(UTC),
            event_type="task_completed",
            entity_type="task",
            entity_id=t_done_today.id,
            source="web",
            summary="Completato task 'Fatto oggi'",
        )
    )
    db_session.commit()

    activities = build_activities_section(db_session, today)
    lines = activities.splitlines()
    assert lines[0] == "- 📅 Tutto il giorno Conferenza"
    assert f"- [ ] Chiamare cliente <!-- task:{t_timed.id} -->" in lines[1]
    assert lines[2] == "- 📅 10:00–11:00 Standup"
    assert "Annullato" not in activities
    assert f"- [ ] Task arretrato <!-- task:{t_overdue.id} -->" in lines
    assert f"- [x] Fatto oggi <!-- task:{t_done_today.id} -->" in lines

    log_section = build_activity_log_section(db_session, today)
    assert log_section == "- 08:15 — Completato task 'Fatto oggi'"


def test_merge_preserves_personal_and_custom_sections() -> None:
    existing = f"""{SECTION_ACTIVITIES}
- [ ] Vecchio task

{SECTION_ACTIVITY_LOG}
- 08:00 — Vecchio log

{SECTION_PERSONAL_NOTES}
Riflessione importante da preservare.

### Idee extra
Contenuto personalizzato.
"""
    merged = merge_daily_note_content(existing, "- [ ] Nuovo task", "- 09:00 — Nuovo log")
    assert "- [ ] Nuovo task" in merged
    assert "- [ ] Vecchio task" not in merged
    assert "- 09:00 — Nuovo log" in merged
    assert "Riflessione importante da preservare." in merged
    assert "### Idee extra\nContenuto personalizzato." in merged


def test_bidirectional_checkbox_sync_and_frozen_past_daily(
    db_session: Session, tmp_path: Path
) -> None:
    storage = LocalWikiStorage(tmp_path / "wiki")
    today = today_local()
    yesterday = today - timedelta(days=1)

    t1 = Task(title="Leggere libro", status=TaskStatus.ACTIVE.value, due_date=today)
    db_session.add(t1)
    db_session.commit()

    _, stored = ensure_daily_note(db_session, storage, today)
    assert f"- [ ] Leggere libro <!-- task:{t1.id} -->" in stored.content

    checked_md = stored.content.replace(
        f"- [ ] Leggere libro <!-- task:{t1.id} -->",
        f"- [x] Leggere libro <!-- task:{t1.id} -->",
    )
    assert extract_task_checkbox_states(checked_md)[t1.id] is True
    toggled = apply_daily_task_toggles(db_session, checked_md, reference_date=today)
    assert toggled == [t1.id]
    db_session.refresh(t1)
    assert t1.status == TaskStatus.DONE.value

    unchecked_md = checked_md.replace(
        f"- [x] Leggere libro <!-- task:{t1.id} -->",
        f"- [ ] Leggere libro <!-- task:{t1.id} -->",
    )
    toggled_back = apply_daily_task_toggles(db_session, unchecked_md, reference_date=today)
    assert toggled_back == [t1.id]
    db_session.refresh(t1)
    assert t1.status == TaskStatus.ACTIVE.value

    # Past daily note must stay frozen
    past_path = daily_note_path(yesterday)
    storage.create_note(past_path, "### Attività del giorno\n- Archivio immutabile\n")
    _, past_stored = sync_daily_note(db_session, storage, yesterday)
    assert "Archivio immutabile" in past_stored.content


def test_rewrite_wikilinks_in_content() -> None:
    text = "Vedi [[Alpha]], [[projects/Alpha|Il progetto]], [[Alpha#Sezione]] e [[Other]]."
    updated = rewrite_wikilinks_in_content(text, "projects/Alpha.md", "archive/AlphaV2.md")
    assert "[[AlphaV2]]" not in updated or "[[archive/AlphaV2]]" in updated
    assert "[[archive/AlphaV2|Il progetto]]" in updated
    assert "[[archive/AlphaV2#Sezione]]" in updated
    assert "[[Other]]" in updated
