from __future__ import annotations

from typing import Any, Literal

from mcp.server.mcpserver.exceptions import ToolError
from sqlalchemy import select

from app.api.v1.wiki import (
    _build_note_out,
    _build_tree,
    _entity_exists,
    _move_note_index_row,
    _resolve_entity_title,
    _rewrite_links_across_vault,
)
from app.mcp.context import current_mcp_principal
from app.mcp.helpers import (
    check_write_access,
    get_db_session,
    get_principal_user_id,
    norm_key,
    require_confirm,
    require_uuid,
    today_for_user,
)
from app.mcp.instance import mcp_server
from app.models.wiki import WikiEntityLink, WikiNote
from app.schemas.wiki import WikiEntityLinkOut, WikiLinkedNoteOut, WikiNoteSummaryOut, WikiTreeOut
from app.services.wiki_daily import (
    apply_daily_task_toggles,
    daily_note_path,
    ensure_daily_note,
    sync_daily_note,
    upsert_wiki_note_index,
)
from app.services.wiki_storage import (
    WikiConflictError,
    WikiStorageError,
    get_wiki_storage,
    normalize_folder_path,
    normalize_note_path,
)


def _raise_wiki_error(exc: WikiStorageError) -> None:
    if isinstance(exc, WikiConflictError):
        raise ToolError(f"{exc} (current_etag={exc.current_etag})") from exc
    raise ToolError(str(exc)) from exc


@mcp_server.tool()
def get_wiki_tree(
    q: str | None = None,
    tag: str | None = None,
) -> dict[str, Any]:
    """List the Itera Wiki folder tree and note summaries, plus today_daily_path.
    Optionally filter the returned `notes` list by query `q` (matches path/title/tags) or `tag`.
    """
    user_id = get_principal_user_id()
    storage = get_wiki_storage(user_id)
    principal = current_mcp_principal.get()
    can_write = principal is None or principal.can_write

    with get_db_session() as db:
        try:
            today = today_for_user(db)
            today_path = daily_note_path(today)
            if can_write:
                ensure_daily_note(db, storage, today)
            listing = storage.list_all()
            storage_paths = set(listing.files)

            existing_notes = {note.path: note for note in db.scalars(select(WikiNote)).all()}
            mutated = can_write
            for rel_path in listing.files:
                if rel_path not in existing_notes:
                    stored = storage.read_note(rel_path)
                    existing_notes[rel_path] = upsert_wiki_note_index(db, stored)
                    mutated = True

            notes_by_path = {
                path: note for path, note in existing_notes.items() if path in storage_paths
            }
            if mutated:
                db.commit()

            norm_q = norm_key(q) if q and q.strip() else ""
            norm_tag = norm_key(tag.lstrip("#")) if tag and tag.strip() else ""

            summaries: list[WikiNoteSummaryOut] = []
            for note in sorted(notes_by_path.values(), key=lambda n: n.path.lower()):
                tags_l = [str(t).lower() for t in (note.tags or [])]
                if norm_tag and norm_tag not in tags_l:
                    continue
                if norm_q:
                    hit = (
                        norm_q in note.path.lower()
                        or norm_q in note.title.lower()
                        or any(norm_q in t for t in tags_l)
                    )
                    if not hit:
                        continue
                summaries.append(
                    WikiNoteSummaryOut(
                        path=note.path,
                        title=note.title,
                        is_daily=note.is_daily,
                        daily_date=note.daily_date,
                        tags=list(note.tags or []),
                        updated_at=note.updated_at,
                    )
                )

            return WikiTreeOut(
                today_daily_path=today_path,
                tree=_build_tree(listing.folders, notes_by_path),
                notes=summaries,
            ).model_dump(mode="json")
        except WikiStorageError as exc:
            _raise_wiki_error(exc)
            raise


@mcp_server.tool()
def get_wiki_note(
    path: str | None = None,
    today_daily: bool = False,
) -> dict[str, Any]:
    """Read a Markdown note from the Itera Wiki (with content, etag, wikilinks, tags, backlinks,
    and linked GTD entities). Set today_daily=True to read/ensure today's Daily Note.
    """
    user_id = get_principal_user_id()
    storage = get_wiki_storage(user_id)
    principal = current_mcp_principal.get()
    can_write = principal is None or principal.can_write

    with get_db_session() as db:
        try:
            today = today_for_user(db)
            today_path = daily_note_path(today)
            if today_daily or (path and normalize_note_path(path) == today_path):
                if can_write or storage.note_exists(today_path):
                    note, stored = ensure_daily_note(db, storage, today)
                else:
                    raise ToolError(
                        f"Today's daily note ({today_path}) does not exist yet "
                        "and MCP is read-only."
                    )
            else:
                if not path or not path.strip():
                    raise ToolError("Provide either `path` or `today_daily=True`")
                norm = normalize_note_path(path)
                stored = storage.read_note(norm)
                note = upsert_wiki_note_index(db, stored)
            db.commit()
            db.refresh(note)
            return _build_note_out(db, note, stored).model_dump(mode="json")
        except WikiStorageError as exc:
            _raise_wiki_error(exc)
            raise


@mcp_server.tool()
def save_wiki_note(
    path: str,
    content: str = "",
    create_only: bool = False,
    expected_etag: str | None = None,
) -> dict[str, Any]:
    """Create or save a Markdown note in the Itera Wiki.
    - Set create_only=True to fail if a note already exists at `path`.
    - Pass `expected_etag` (from get_wiki_note) for optimistic concurrency checks when updating.
    - Saving today's Daily Note automatically syncs toggled GTD task checkboxes.
    """
    check_write_access()
    user_id = get_principal_user_id()
    storage = get_wiki_storage(user_id)

    with get_db_session() as db:
        try:
            norm = normalize_note_path(path)
            today = today_for_user(db)
            toggled_ids = []

            if create_only:
                stored = storage.create_note(norm, content)
                note = upsert_wiki_note_index(db, stored)
            elif norm == daily_note_path(today):
                toggled_ids = apply_daily_task_toggles(db, content, reference_date=today)
                note, stored = sync_daily_note(
                    db,
                    storage,
                    today,
                    preserve_from_content=content,
                )
            else:
                stored = storage.write_note(norm, content, expected_etag=expected_etag)
                note = upsert_wiki_note_index(db, stored)

            db.commit()
            db.refresh(note)
            return _build_note_out(db, note, stored, toggled_task_ids=toggled_ids).model_dump(
                mode="json"
            )
        except WikiStorageError as exc:
            _raise_wiki_error(exc)
            raise


@mcp_server.tool()
def move_or_delete_wiki_note(
    action: Literal["move", "delete"],
    path: str,
    destination_path: str | None = None,
    update_wikilinks: bool = True,
    confirm: bool = False,
) -> dict[str, Any]:
    """Move/rename a Wiki note (optionally rewriting [[wikilinks]] across the vault) or
    permanently delete a Wiki note (requires confirm=True).
    """
    check_write_access()
    user_id = get_principal_user_id()
    storage = get_wiki_storage(user_id)

    with get_db_session() as db:
        try:
            src = normalize_note_path(path)
            if action == "delete":
                require_confirm(confirm, f"delete wiki note '{src}'")
                storage.delete_note(src)
                note = db.scalar(select(WikiNote).where(WikiNote.path == src))
                if note is not None:
                    db.delete(note)
                db.commit()
                return {"deleted": True, "path": src}

            if not destination_path or not destination_path.strip():
                raise ToolError("destination_path is required for action='move'")
            dst = normalize_note_path(destination_path)
            stored = storage.move_note(src, dst)
            note = _move_note_index_row(db, src, stored)
            if update_wikilinks and src != dst:
                _rewrite_links_across_vault(db, storage, [(src, dst)])
            db.commit()
            db.refresh(note)
            return _build_note_out(db, note, stored).model_dump(mode="json")
        except WikiStorageError as exc:
            _raise_wiki_error(exc)
            raise


@mcp_server.tool()
def manage_wiki_folder(
    action: Literal["create", "move", "delete"],
    path: str,
    destination_path: str | None = None,
    update_wikilinks: bool = True,
    confirm: bool = False,
) -> dict[str, Any]:
    """Create, move/rename, or permanently delete a Wiki folder (and its notes).
    action='delete' requires confirm=True.
    """
    check_write_access()
    user_id = get_principal_user_id()
    storage = get_wiki_storage(user_id)

    with get_db_session() as db:
        try:
            norm = normalize_folder_path(path)
            if action == "create":
                storage.create_folder(norm)
                return {"path": norm, "name": norm.split("/")[-1]}

            if action == "move":
                if not destination_path or not destination_path.strip():
                    raise ToolError("destination_path is required for action='move'")
                dst = normalize_folder_path(destination_path)
                moved_pairs = storage.move_folder(norm, dst)
                for old_path, new_path in moved_pairs:
                    stored = storage.read_note(new_path)
                    _move_note_index_row(db, old_path, stored)
                if update_wikilinks and moved_pairs:
                    _rewrite_links_across_vault(db, storage, moved_pairs)
                db.commit()
                return {
                    "path": dst,
                    "name": dst.split("/")[-1],
                    "moved_notes_count": len(moved_pairs),
                }

            require_confirm(confirm, f"delete wiki folder '{norm}' and all notes inside it")
            deleted_paths = storage.delete_folder(norm)
            if deleted_paths:
                notes = db.scalars(select(WikiNote).where(WikiNote.path.in_(deleted_paths))).all()
                for note in notes:
                    db.delete(note)
            db.commit()
            return {"deleted": True, "path": norm, "deleted_notes_count": len(deleted_paths)}
        except WikiStorageError as exc:
            _raise_wiki_error(exc)
            raise


@mcp_server.tool()
def manage_wiki_links(
    action: Literal["list_by_entity", "add", "remove"],
    entity_type: Literal["project", "goal", "task"] | None = None,
    entity_id: str | None = None,
    note_path: str | None = None,
    link_id: str | None = None,
) -> dict[str, Any] | list[dict[str, Any]]:
    """Manage links between Wiki notes and Itera GTD entities (project, goal, task).
    - action='list_by_entity': list all notes linked to (entity_type, entity_id).
    - action='add': link `note_path` to (entity_type, entity_id).
    - action='remove': remove a link by `link_id`.
    """
    if action != "list_by_entity":
        check_write_access()

    with get_db_session() as db:
        if action == "list_by_entity":
            if entity_type is None:
                raise ToolError("entity_type is required for list_by_entity")
            eid = require_uuid(entity_id, "entity_id")
            rows = list(
                db.execute(
                    select(WikiEntityLink, WikiNote)
                    .join(WikiNote, WikiNote.path == WikiEntityLink.note_path)
                    .where(
                        WikiEntityLink.entity_type == entity_type,
                        WikiEntityLink.entity_id == eid,
                    )
                    .order_by(WikiNote.updated_at.desc())
                ).all()
            )
            return [
                WikiLinkedNoteOut(
                    link_id=link.id,
                    note_path=note.path,
                    note_title=note.title,
                    is_daily=note.is_daily,
                    daily_date=note.daily_date,
                    updated_at=note.updated_at,
                ).model_dump(mode="json")
                for link, note in rows
            ]

        if action == "add":
            if not note_path or not note_path.strip():
                raise ToolError("note_path is required for action='add'")
            if entity_type is None:
                raise ToolError("entity_type is required for action='add'")
            eid = require_uuid(entity_id, "entity_id")

            user_id = get_principal_user_id()
            storage = get_wiki_storage(user_id)
            try:
                norm = normalize_note_path(note_path)
                if not storage.note_exists(norm):
                    raise ToolError(f"Wiki note not found: {norm}")
                note = db.scalar(select(WikiNote).where(WikiNote.path == norm))
                if note is None:
                    stored = storage.read_note(norm)
                    upsert_wiki_note_index(db, stored)
            except WikiStorageError as exc:
                _raise_wiki_error(exc)

            if not _entity_exists(db, entity_type, eid):
                raise ToolError(f"{entity_type} not found: {entity_id}")

            existing = db.scalar(
                select(WikiEntityLink).where(
                    WikiEntityLink.note_path == norm,
                    WikiEntityLink.entity_type == entity_type,
                    WikiEntityLink.entity_id == eid,
                )
            )
            if existing is not None:
                link = existing
            else:
                link = WikiEntityLink(
                    note_path=norm,
                    entity_type=entity_type,
                    entity_id=eid,
                )
                db.add(link)
                db.commit()
                db.refresh(link)

            return WikiEntityLinkOut(
                id=link.id,
                note_path=link.note_path,
                entity_type=link.entity_type,  # type: ignore[arg-type]
                entity_id=link.entity_id,
                entity_title=_resolve_entity_title(db, link.entity_type, link.entity_id),
                created_at=link.created_at,
            ).model_dump(mode="json")

        lid = require_uuid(link_id, "link_id")
        link = db.get(WikiEntityLink, lid)
        if link is None:
            raise ToolError(f"Wiki entity link not found: {link_id}")
        db.delete(link)
        db.commit()
        return {"deleted": True, "link_id": str(lid)}
