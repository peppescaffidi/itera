from __future__ import annotations

import uuid
from pathlib import PurePosixPath
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.core.auth import get_current_user
from app.core.database import get_db
from app.models.goal import Goal
from app.models.project import Project
from app.models.task import Task
from app.models.user import User
from app.models.wiki import WikiEntityLink, WikiNote
from app.schemas.wiki import (
    WikiBacklinkOut,
    WikiEntityLinkCreateIn,
    WikiEntityLinkOut,
    WikiEntityType,
    WikiFolderCreateIn,
    WikiFolderMoveIn,
    WikiFolderOut,
    WikiLinkedNoteOut,
    WikiMoveIn,
    WikiNoteCreateIn,
    WikiNoteOut,
    WikiNoteSaveIn,
    WikiNoteSummaryOut,
    WikiTreeNodeOut,
    WikiTreeOut,
)
from app.services.task_completion import today_local
from app.services.wiki_daily import (
    apply_daily_task_toggles,
    daily_note_path,
    ensure_daily_note,
    rewrite_wikilinks_in_content,
    sync_daily_note,
    upsert_wiki_note_index,
)
from app.services.wiki_storage import (
    DAILY_FOLDER,
    StoredNote,
    WikiConflictError,
    WikiNotFoundError,
    WikiStorageBackend,
    WikiStorageError,
    WikiValidationError,
    get_wiki_storage,
    normalize_folder_path,
    normalize_note_path,
)

router = APIRouter(prefix="/wiki", tags=["wiki"])


def get_user_wiki_storage(user: User = Depends(get_current_user)) -> WikiStorageBackend:
    """FastAPI dependency returning the authenticated user's namespaced Wiki storage."""
    return get_wiki_storage(user.id)


def _handle_storage_error(exc: WikiStorageError) -> HTTPException:
    if isinstance(exc, WikiValidationError):
        return HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))
    if isinstance(exc, WikiNotFoundError):
        return HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc))
    if isinstance(exc, WikiConflictError):
        return HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={"message": str(exc), "current_etag": exc.current_etag},
        )
    return HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=str(exc))


def _resolve_entity_title(db: Session, entity_type: str, entity_id: uuid.UUID) -> str | None:
    if entity_type == "project":
        project = db.get(Project, entity_id)
        return project.name if project else None
    if entity_type == "goal":
        goal = db.get(Goal, entity_id)
        return goal.title if goal else None
    if entity_type == "task":
        task = db.get(Task, entity_id)
        return task.title if task else None
    return None


def _entity_exists(db: Session, entity_type: str, entity_id: uuid.UUID) -> bool:
    return _resolve_entity_title(db, entity_type, entity_id) is not None


def _compute_backlinks(db: Session, note: WikiNote) -> list[WikiBacklinkOut]:
    path_no_ext = note.path[:-3].lower() if note.path.endswith(".md") else note.path.lower()
    stem = PurePosixPath(path_no_ext).name.lower()
    title_lower = note.title.strip().lower()
    candidates = {path_no_ext, stem, title_lower}
    candidates.discard("")

    all_notes = db.scalars(select(WikiNote).where(WikiNote.path != note.path)).all()
    backlinks: list[WikiBacklinkOut] = []
    for other in all_notes:
        links = {str(item).strip().lower() for item in (other.wikilinks or [])}
        if links & candidates:
            backlinks.append(WikiBacklinkOut(path=other.path, title=other.title))
    backlinks.sort(key=lambda b: (b.title.lower(), b.path.lower()))
    return backlinks


def _build_entity_links_out(db: Session, note_path: str) -> list[WikiEntityLinkOut]:
    rows = db.scalars(
        select(WikiEntityLink)
        .where(WikiEntityLink.note_path == note_path)
        .order_by(WikiEntityLink.created_at.asc())
    ).all()
    out: list[WikiEntityLinkOut] = []
    for row in rows:
        out.append(
            WikiEntityLinkOut(
                id=row.id,
                note_path=row.note_path,
                entity_type=row.entity_type,  # type: ignore[arg-type]
                entity_id=row.entity_id,
                entity_title=_resolve_entity_title(db, row.entity_type, row.entity_id),
                created_at=row.created_at,
            )
        )
    return out


def _build_note_out(
    db: Session,
    note: WikiNote,
    stored: StoredNote,
    *,
    toggled_task_ids: list[uuid.UUID] | None = None,
) -> WikiNoteOut:
    today_path = daily_note_path(today_local())
    return WikiNoteOut(
        path=stored.path,
        title=note.title,
        content=stored.content,
        etag=stored.etag,
        is_daily=note.is_daily,
        daily_date=note.daily_date,
        is_today_daily=stored.path == today_path,
        wikilinks=list(note.wikilinks or []),
        tags=list(note.tags or []),
        backlinks=_compute_backlinks(db, note),
        entity_links=_build_entity_links_out(db, stored.path),
        toggled_task_ids=toggled_task_ids or [],
        created_at=note.created_at,
        updated_at=note.updated_at,
    )


def _sort_tree_children(nodes: list[WikiTreeNodeOut], parent_path: str) -> list[WikiTreeNodeOut]:
    for node in nodes:
        if node.type == "folder":
            node.children = _sort_tree_children(node.children, node.path)

    if parent_path == DAILY_FOLDER:
        nodes.sort(key=lambda n: (0 if n.type == "folder" else 1, n.name.lower()), reverse=False)
        folders = [n for n in nodes if n.type == "folder"]
        files = sorted([n for n in nodes if n.type == "file"], key=lambda n: n.name, reverse=True)
        return folders + files

    if parent_path == "":
        folders = [n for n in nodes if n.type == "folder"]
        files = [n for n in nodes if n.type == "file"]
        folders.sort(key=lambda n: (0 if n.path == DAILY_FOLDER else 1, n.name.lower()))
        files.sort(key=lambda n: n.name.lower())
        return folders + files

    nodes.sort(key=lambda n: (0 if n.type == "folder" else 1, n.name.lower()))
    return nodes


def _build_tree(folders: list[str], notes_by_path: dict[str, WikiNote]) -> list[WikiTreeNodeOut]:
    folder_nodes: dict[str, WikiTreeNodeOut] = {}
    roots: list[WikiTreeNodeOut] = []

    def _ensure_folder(folder_path: str) -> WikiTreeNodeOut:
        if folder_path in folder_nodes:
            return folder_nodes[folder_path]
        parts = folder_path.split("/")
        name = parts[-1]
        node = WikiTreeNodeOut(name=name, path=folder_path, type="folder", children=[])
        folder_nodes[folder_path] = node
        if len(parts) == 1:
            roots.append(node)
        else:
            parent_node = _ensure_folder("/".join(parts[:-1]))
            parent_node.children.append(node)
        return node

    for folder_path in folders:
        _ensure_folder(folder_path)

    for path, note in sorted(notes_by_path.items()):
        parts = path.split("/")
        file_node = WikiTreeNodeOut(
            name=parts[-1],
            path=path,
            type="file",
            title=note.title,
            is_daily=note.is_daily,
            daily_date=note.daily_date,
            updated_at=note.updated_at,
            children=[],
        )
        if len(parts) == 1:
            roots.append(file_node)
        else:
            parent_node = _ensure_folder("/".join(parts[:-1]))
            parent_node.children.append(file_node)

    return _sort_tree_children(roots, "")


def _rewrite_links_across_vault(
    db: Session,
    storage: WikiStorageBackend,
    renames: list[tuple[str, str]],
) -> None:
    if not renames:
        return
    excluded = {new_path for _, new_path in renames}
    listing = storage.list_all()
    for rel_path in listing.files:
        if rel_path in excluded:
            continue
        stored = storage.read_note(rel_path)
        updated_content = stored.content
        for old_path, new_path in renames:
            updated_content = rewrite_wikilinks_in_content(updated_content, old_path, new_path)
        if updated_content != stored.content:
            rewritten = storage.write_note(rel_path, updated_content, expected_etag=None)
            upsert_wiki_note_index(db, rewritten)


def _move_note_index_row(db: Session, old_path: str, stored: StoredNote) -> WikiNote:
    note = db.scalar(select(WikiNote).where(WikiNote.path == old_path))
    if note is None:
        return upsert_wiki_note_index(db, stored)

    note.path = stored.path
    db.flush()

    db.execute(
        update(WikiEntityLink)
        .where(WikiEntityLink.note_path == old_path)
        .values(note_path=stored.path)
    )
    return upsert_wiki_note_index(db, stored)


@router.get("/tree", response_model=WikiTreeOut)
def get_wiki_tree(
    db: Session = Depends(get_db),
    storage: WikiStorageBackend = Depends(get_user_wiki_storage),
) -> WikiTreeOut:
    try:
        today = today_local()
        today_path = daily_note_path(today)
        ensure_daily_note(db, storage, today)
        listing = storage.list_all()
        storage_paths = set(listing.files)

        existing_notes = {
            note.path: note for note in db.scalars(select(WikiNote)).all()
        }

        for rel_path in listing.files:
            if rel_path not in existing_notes:
                stored = storage.read_note(rel_path)
                existing_notes[rel_path] = upsert_wiki_note_index(db, stored)

        notes_by_path: dict[str, WikiNote] = {
            path: note for path, note in existing_notes.items() if path in storage_paths
        }
        db.commit()

        summaries = [
            WikiNoteSummaryOut(
                path=note.path,
                title=note.title,
                is_daily=note.is_daily,
                daily_date=note.daily_date,
                tags=list(note.tags or []),
                updated_at=note.updated_at,
            )
            for note in sorted(notes_by_path.values(), key=lambda n: n.path.lower())
        ]
        return WikiTreeOut(
            today_daily_path=today_path,
            tree=_build_tree(listing.folders, notes_by_path),
            notes=summaries,
        )
    except WikiStorageError as exc:
        raise _handle_storage_error(exc) from exc


@router.post("/daily/today", response_model=WikiNoteOut)
def ensure_today_daily_note(
    db: Session = Depends(get_db),
    storage: WikiStorageBackend = Depends(get_user_wiki_storage),
) -> WikiNoteOut:
    try:
        note, stored = ensure_daily_note(db, storage, today_local())
        db.commit()
        db.refresh(note)
        return _build_note_out(db, note, stored)
    except WikiStorageError as exc:
        raise _handle_storage_error(exc) from exc


@router.get("/notes", response_model=WikiNoteOut)
def get_wiki_note(
    path: str = Query(..., min_length=1),
    db: Session = Depends(get_db),
    storage: WikiStorageBackend = Depends(get_user_wiki_storage),
) -> WikiNoteOut:
    try:
        norm = normalize_note_path(path)
        today = today_local()
        if norm == daily_note_path(today):
            note, stored = ensure_daily_note(db, storage, today)
        else:
            stored = storage.read_note(norm)
            note = upsert_wiki_note_index(db, stored)
        db.commit()
        db.refresh(note)
        return _build_note_out(db, note, stored)
    except WikiStorageError as exc:
        raise _handle_storage_error(exc) from exc


@router.post("/notes", response_model=WikiNoteOut, status_code=status.HTTP_201_CREATED)
def create_wiki_note(
    payload: WikiNoteCreateIn,
    db: Session = Depends(get_db),
    storage: WikiStorageBackend = Depends(get_user_wiki_storage),
) -> WikiNoteOut:
    try:
        norm = normalize_note_path(payload.path)
        stored = storage.create_note(norm, payload.content)
        note = upsert_wiki_note_index(db, stored)
        db.commit()
        db.refresh(note)
        return _build_note_out(db, note, stored)
    except WikiStorageError as exc:
        raise _handle_storage_error(exc) from exc


@router.put("/notes", response_model=WikiNoteOut)
def save_wiki_note(
    payload: WikiNoteSaveIn,
    db: Session = Depends(get_db),
    storage: WikiStorageBackend = Depends(get_user_wiki_storage),
) -> WikiNoteOut:
    try:
        norm = normalize_note_path(payload.path)
        today = today_local()
        toggled_ids: list[uuid.UUID] = []

        if norm == daily_note_path(today):
            toggled_ids = apply_daily_task_toggles(db, payload.content, reference_date=today)
            note, stored = sync_daily_note(
                db,
                storage,
                today,
                preserve_from_content=payload.content,
            )
        else:
            stored = storage.write_note(norm, payload.content, expected_etag=payload.expected_etag)
            note = upsert_wiki_note_index(db, stored)

        db.commit()
        db.refresh(note)
        return _build_note_out(db, note, stored, toggled_task_ids=toggled_ids)
    except WikiStorageError as exc:
        raise _handle_storage_error(exc) from exc


@router.patch("/notes/move", response_model=WikiNoteOut)
def move_wiki_note(
    payload: WikiMoveIn,
    db: Session = Depends(get_db),
    storage: WikiStorageBackend = Depends(get_user_wiki_storage),
) -> WikiNoteOut:
    try:
        src = normalize_note_path(payload.source_path)
        dst = normalize_note_path(payload.destination_path)
        stored = storage.move_note(src, dst)
        note = _move_note_index_row(db, src, stored)
        if payload.update_wikilinks and src != dst:
            _rewrite_links_across_vault(db, storage, [(src, dst)])
        db.commit()
        db.refresh(note)
        return _build_note_out(db, note, stored)
    except WikiStorageError as exc:
        raise _handle_storage_error(exc) from exc


@router.delete("/notes", status_code=status.HTTP_204_NO_CONTENT)
def delete_wiki_note(
    path: str = Query(..., min_length=1),
    db: Session = Depends(get_db),
    storage: WikiStorageBackend = Depends(get_user_wiki_storage),
) -> Response:
    try:
        norm = normalize_note_path(path)
        storage.delete_note(norm)
        note = db.scalar(select(WikiNote).where(WikiNote.path == norm))
        if note is not None:
            db.delete(note)
        db.commit()
        return Response(status_code=status.HTTP_204_NO_CONTENT)
    except WikiStorageError as exc:
        raise _handle_storage_error(exc) from exc


@router.post("/folders", response_model=WikiFolderOut, status_code=status.HTTP_201_CREATED)
def create_wiki_folder(
    payload: WikiFolderCreateIn,
    storage: WikiStorageBackend = Depends(get_user_wiki_storage),
) -> WikiFolderOut:
    try:
        norm = normalize_folder_path(payload.path)
        storage.create_folder(norm)
        return WikiFolderOut(path=norm, name=norm.split("/")[-1])
    except WikiStorageError as exc:
        raise _handle_storage_error(exc) from exc


@router.patch("/folders/move", response_model=WikiFolderOut)
def move_wiki_folder(
    payload: WikiFolderMoveIn,
    db: Session = Depends(get_db),
    storage: WikiStorageBackend = Depends(get_user_wiki_storage),
) -> WikiFolderOut:
    try:
        src = normalize_folder_path(payload.source_path)
        dst = normalize_folder_path(payload.destination_path)
        moved_pairs = storage.move_folder(src, dst)
        for old_path, new_path in moved_pairs:
            stored = storage.read_note(new_path)
            _move_note_index_row(db, old_path, stored)
        if payload.update_wikilinks and moved_pairs:
            _rewrite_links_across_vault(db, storage, moved_pairs)
        db.commit()
        return WikiFolderOut(path=dst, name=dst.split("/")[-1])
    except WikiStorageError as exc:
        raise _handle_storage_error(exc) from exc


@router.delete("/folders", status_code=status.HTTP_204_NO_CONTENT)
def delete_wiki_folder(
    path: str = Query(..., min_length=1),
    db: Session = Depends(get_db),
    storage: WikiStorageBackend = Depends(get_user_wiki_storage),
) -> Response:
    try:
        norm = normalize_folder_path(path)
        deleted_paths = storage.delete_folder(norm)
        if deleted_paths:
            notes = db.scalars(select(WikiNote).where(WikiNote.path.in_(deleted_paths))).all()
            for note in notes:
                db.delete(note)
        db.commit()
        return Response(status_code=status.HTTP_204_NO_CONTENT)
    except WikiStorageError as exc:
        raise _handle_storage_error(exc) from exc


@router.post("/notes/links", response_model=WikiEntityLinkOut, status_code=status.HTTP_201_CREATED)
def create_wiki_entity_link(
    payload: WikiEntityLinkCreateIn,
    db: Session = Depends(get_db),
    storage: WikiStorageBackend = Depends(get_user_wiki_storage),
) -> WikiEntityLinkOut:
    try:
        norm = normalize_note_path(payload.note_path)
        if not storage.note_exists(norm):
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Nota non trovata: {norm}",
            )
        note = db.scalar(select(WikiNote).where(WikiNote.path == norm))
        if note is None:
            stored = storage.read_note(norm)
            note = upsert_wiki_note_index(db, stored)

        if not _entity_exists(db, payload.entity_type, payload.entity_id):
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Entità {payload.entity_type} non trovata: {payload.entity_id}",
            )

        existing = db.scalar(
            select(WikiEntityLink).where(
                WikiEntityLink.note_path == norm,
                WikiEntityLink.entity_type == payload.entity_type,
                WikiEntityLink.entity_id == payload.entity_id,
            )
        )
        if existing is not None:
            link = existing
        else:
            link = WikiEntityLink(
                note_path=norm,
                entity_type=payload.entity_type,
                entity_id=payload.entity_id,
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
        )
    except WikiStorageError as exc:
        raise _handle_storage_error(exc) from exc


@router.delete("/notes/links/{link_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_wiki_entity_link(
    link_id: uuid.UUID,
    db: Session = Depends(get_db),
) -> Response:
    link = db.get(WikiEntityLink, link_id)
    if link is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Collegamento non trovato.",
        )
    db.delete(link)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/links/by-entity", response_model=list[WikiLinkedNoteOut])
def get_wiki_links_by_entity(
    entity_type: WikiEntityType = Query(...),
    entity_id: uuid.UUID = Query(...),
    db: Session = Depends(get_db),
) -> list[WikiLinkedNoteOut]:
    rows: list[Any] = list(
        db.execute(
            select(WikiEntityLink, WikiNote)
            .join(WikiNote, WikiNote.path == WikiEntityLink.note_path)
            .where(
                WikiEntityLink.entity_type == entity_type,
                WikiEntityLink.entity_id == entity_id,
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
        )
        for link, note in rows
    ]
