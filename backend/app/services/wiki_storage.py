from __future__ import annotations

import hashlib
import shutil
import uuid
from abc import ABC, abstractmethod
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from app.core.config import settings

DAILY_FOLDER = "daily"
KEEP_MARKER = ".keep"


class WikiStorageError(Exception):
    """Base error for wiki storage operations."""


class WikiNotFoundError(WikiStorageError):
    """Raised when a requested wiki note or folder does not exist."""


class WikiConflictError(WikiStorageError):
    """Raised when creating an existing note or failing an optimistic lock check."""

    def __init__(self, message: str, current_etag: str | None = None) -> None:
        super().__init__(message)
        self.current_etag = current_etag


class WikiValidationError(WikiStorageError):
    """Raised when a wiki path or folder operation is invalid."""


@dataclass(frozen=True)
class StoredNote:
    path: str
    content: str
    etag: str
    updated_at: datetime


@dataclass(frozen=True)
class StorageListing:
    folders: list[str]
    files: list[str]


def _validate_segments(raw: str) -> list[str]:
    if "\x00" in raw or "\\" in raw:
        raise WikiValidationError("Il percorso contiene caratteri non validi.")
    cleaned = raw.strip().strip("/")
    if not cleaned:
        raise WikiValidationError("Il percorso non può essere vuoto.")
    segments = cleaned.split("/")
    for seg in segments:
        if not seg or seg == KEEP_MARKER or all(ch == "." for ch in seg):
            raise WikiValidationError(f"Segmento percorso non valido: '{seg}'")
    return segments


def normalize_note_path(path: str) -> str:
    """Validate and normalize a relative Markdown note path."""
    segments = _validate_segments(path)
    filename = segments[-1]
    if not filename.endswith(".md"):
        raise WikiValidationError("Solo file Markdown (.md) sono supportati")
    if filename == ".md":
        raise WikiValidationError("Il nome del file non può essere vuoto.")
    return "/".join(segments)


def normalize_folder_path(path: str) -> str:
    """Validate and normalize a relative folder path."""
    segments = _validate_segments(path)
    return "/".join(segments)


def _compute_etag(content: str) -> str:
    return hashlib.sha256(content.encode("utf-8")).hexdigest()


def _parent_folders(rel_path: str) -> list[str]:
    parts = rel_path.split("/")[:-1]
    out: list[str] = []
    for idx in range(1, len(parts) + 1):
        out.append("/".join(parts[:idx]))
    return out


class WikiStorageBackend(ABC):
    """Abstract storage interface for wiki Markdown files and folders."""

    @abstractmethod
    def list_all(self) -> StorageListing: ...

    @abstractmethod
    def read_note(self, path: str) -> StoredNote: ...

    @abstractmethod
    def create_note(self, path: str, content: str) -> StoredNote: ...

    @abstractmethod
    def write_note(
        self, path: str, content: str, expected_etag: str | None = None
    ) -> StoredNote: ...

    @abstractmethod
    def move_note(self, source_path: str, destination_path: str) -> StoredNote: ...

    @abstractmethod
    def delete_note(self, path: str) -> None: ...

    @abstractmethod
    def create_folder(self, folder_path: str) -> None: ...

    @abstractmethod
    def move_folder(self, source_folder: str, destination_folder: str) -> list[tuple[str, str]]: ...

    @abstractmethod
    def delete_folder(self, folder_path: str) -> list[str]: ...

    @abstractmethod
    def note_exists(self, path: str) -> bool: ...

    @abstractmethod
    def folder_exists(self, folder_path: str) -> bool: ...

    @abstractmethod
    def delete_user_namespace(self) -> None: ...


class LocalWikiStorage(WikiStorageBackend):
    """Local filesystem storage adapter for development and testing."""

    def __init__(self, base_dir: str | Path) -> None:
        self.base_dir = Path(base_dir).resolve()
        self.base_dir.mkdir(parents=True, exist_ok=True)

    def _resolve(self, rel_path: str) -> Path:
        candidate = (self.base_dir / rel_path).resolve()
        if not candidate.is_relative_to(self.base_dir):
            raise WikiValidationError("Accesso al percorso non consentito.")
        return candidate

    def list_all(self) -> StorageListing:
        folders: set[str] = set()
        files: list[str] = []
        if not self.base_dir.exists():
            return StorageListing(folders=[], files=[])

        for entry in sorted(self.base_dir.rglob("*")):
            rel = entry.relative_to(self.base_dir).as_posix()
            if entry.is_dir():
                folders.add(rel)
            elif entry.is_file():
                if entry.name == KEEP_MARKER:
                    for parent in _parent_folders(rel):
                        folders.add(parent)
                elif entry.name.endswith(".md"):
                    files.append(rel)
                    for parent in _parent_folders(rel):
                        folders.add(parent)

        return StorageListing(folders=sorted(folders), files=sorted(files))

    def read_note(self, path: str) -> StoredNote:
        norm = normalize_note_path(path)
        target = self._resolve(norm)
        if not target.is_file():
            raise WikiNotFoundError(f"Nota non trovata: {norm}")
        content = target.read_text(encoding="utf-8")
        stat = target.stat()
        return StoredNote(
            path=norm,
            content=content,
            etag=_compute_etag(content),
            updated_at=datetime.fromtimestamp(stat.st_mtime, tz=UTC),
        )

    def create_note(self, path: str, content: str) -> StoredNote:
        norm = normalize_note_path(path)
        target = self._resolve(norm)
        if target.exists():
            existing = target.read_text(encoding="utf-8") if target.is_file() else None
            raise WikiConflictError(
                f"Una nota esiste già in '{norm}'.",
                current_etag=_compute_etag(existing) if existing is not None else None,
            )
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content, encoding="utf-8")
        stat = target.stat()
        return StoredNote(
            path=norm,
            content=content,
            etag=_compute_etag(content),
            updated_at=datetime.fromtimestamp(stat.st_mtime, tz=UTC),
        )

    def write_note(self, path: str, content: str, expected_etag: str | None = None) -> StoredNote:
        norm = normalize_note_path(path)
        target = self._resolve(norm)
        if expected_etag is not None and target.is_file():
            current_content = target.read_text(encoding="utf-8")
            current_etag = _compute_etag(current_content)
            if current_etag != expected_etag:
                raise WikiConflictError(
                    "La nota è stata modificata da un'altra sessione.",
                    current_etag=current_etag,
                )
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content, encoding="utf-8")
        stat = target.stat()
        return StoredNote(
            path=norm,
            content=content,
            etag=_compute_etag(content),
            updated_at=datetime.fromtimestamp(stat.st_mtime, tz=UTC),
        )

    def move_note(self, source_path: str, destination_path: str) -> StoredNote:
        src = normalize_note_path(source_path)
        dst = normalize_note_path(destination_path)
        src_target = self._resolve(src)
        dst_target = self._resolve(dst)
        if not src_target.is_file():
            raise WikiNotFoundError(f"Nota non trovata: {src}")
        if src == dst:
            return self.read_note(src)
        if dst_target.exists():
            existing = dst_target.read_text(encoding="utf-8") if dst_target.is_file() else None
            raise WikiConflictError(
                f"Una nota esiste già in '{dst}'.",
                current_etag=_compute_etag(existing) if existing is not None else None,
            )
        dst_target.parent.mkdir(parents=True, exist_ok=True)
        shutil.move(str(src_target), str(dst_target))
        return self.read_note(dst)

    def delete_note(self, path: str) -> None:
        norm = normalize_note_path(path)
        target = self._resolve(norm)
        if not target.is_file():
            raise WikiNotFoundError(f"Nota non trovata: {norm}")
        target.unlink()

    def create_folder(self, folder_path: str) -> None:
        norm = normalize_folder_path(folder_path)
        target = self._resolve(norm)
        target.mkdir(parents=True, exist_ok=True)
        keep_file = target / KEEP_MARKER
        if not keep_file.exists():
            keep_file.write_text("", encoding="utf-8")

    def move_folder(self, source_folder: str, destination_folder: str) -> list[tuple[str, str]]:
        src = normalize_folder_path(source_folder)
        dst = normalize_folder_path(destination_folder)
        if src == DAILY_FOLDER:
            raise WikiValidationError("La cartella 'daily' non può essere spostata o rinominata.")
        if dst == src or dst.startswith(f"{src}/"):
            raise WikiValidationError("Impossibile spostare una cartella dentro sé stessa.")
        src_target = self._resolve(src)
        dst_target = self._resolve(dst)
        if not src_target.is_dir():
            raise WikiNotFoundError(f"Cartella non trovata: {src}")
        if dst_target.exists():
            raise WikiConflictError(f"Una cartella esiste già in '{dst}'.")

        moved_notes: list[tuple[str, str]] = []
        for entry in sorted(src_target.rglob("*.md")):
            if entry.is_file():
                rel_inside = entry.relative_to(src_target).as_posix()
                moved_notes.append((f"{src}/{rel_inside}", f"{dst}/{rel_inside}"))

        dst_target.parent.mkdir(parents=True, exist_ok=True)
        shutil.move(str(src_target), str(dst_target))
        return moved_notes

    def delete_folder(self, folder_path: str) -> list[str]:
        norm = normalize_folder_path(folder_path)
        if norm == DAILY_FOLDER:
            raise WikiValidationError("La cartella 'daily' non può essere eliminata.")
        target = self._resolve(norm)
        if not target.is_dir():
            raise WikiNotFoundError(f"Cartella non trovata: {norm}")
        deleted_notes: list[str] = []
        for entry in sorted(target.rglob("*.md")):
            if entry.is_file():
                deleted_notes.append(entry.relative_to(self.base_dir).as_posix())
        shutil.rmtree(target)
        return deleted_notes

    def note_exists(self, path: str) -> bool:
        norm = normalize_note_path(path)
        return self._resolve(norm).is_file()

    def folder_exists(self, folder_path: str) -> bool:
        norm = normalize_folder_path(folder_path)
        return self._resolve(norm).is_dir()

    def delete_user_namespace(self) -> None:
        if self.base_dir.exists():
            shutil.rmtree(self.base_dir, ignore_errors=True)


def _is_precondition_failed(exc: Exception) -> bool:
    return exc.__class__.__name__ == "PreconditionFailed"


def _is_not_found(exc: Exception) -> bool:
    return exc.__class__.__name__ == "NotFound"


class GCSWikiStorage(WikiStorageBackend):
    """Google Cloud Storage adapter using Application Default Credentials (ADC)."""

    def __init__(
        self,
        bucket_name: str,
        prefix: str = "",
        client: Any | None = None,
    ) -> None:
        if not bucket_name.strip():
            raise WikiValidationError("wiki_gcs_bucket è obbligatorio per lo storage GCS.")
        self.bucket_name = bucket_name.strip()
        self.prefix = prefix.strip().strip("/")
        if client is None:
            from google.cloud import storage  # type: ignore[import-untyped]

            client = storage.Client()
        self._client = client
        self._bucket = self._client.bucket(self.bucket_name)

    def _blob_name(self, rel_path: str) -> str:
        return f"{self.prefix}/{rel_path}" if self.prefix else rel_path

    def _strip_prefix(self, blob_name: str) -> str | None:
        if not self.prefix:
            return blob_name
        expected = f"{self.prefix}/"
        if not blob_name.startswith(expected):
            return None
        return blob_name[len(expected) :]

    def _to_stored_note(self, norm_path: str, blob: Any, content: str) -> StoredNote:
        updated = getattr(blob, "updated", None) or datetime.now(UTC)
        if updated.tzinfo is None:
            updated = updated.replace(tzinfo=UTC)
        generation = getattr(blob, "generation", None)
        etag = str(generation) if generation is not None else _compute_etag(content)
        return StoredNote(path=norm_path, content=content, etag=etag, updated_at=updated)

    def list_all(self) -> StorageListing:
        folders: set[str] = set()
        files: list[str] = []
        list_prefix = f"{self.prefix}/" if self.prefix else None
        blobs = self._bucket.list_blobs(prefix=list_prefix)
        for blob in blobs:
            rel = self._strip_prefix(blob.name)
            if not rel or rel.endswith("/"):
                continue
            if rel.endswith(f"/{KEEP_MARKER}") or rel == KEEP_MARKER:
                for parent in _parent_folders(rel):
                    folders.add(parent)
            elif rel.endswith(".md"):
                files.append(rel)
                for parent in _parent_folders(rel):
                    folders.add(parent)
        return StorageListing(folders=sorted(folders), files=sorted(files))

    def read_note(self, path: str) -> StoredNote:
        norm = normalize_note_path(path)
        blob = self._bucket.blob(self._blob_name(norm))
        try:
            content = blob.download_as_text(encoding="utf-8")
        except Exception as exc:
            if _is_not_found(exc):
                raise WikiNotFoundError(f"Nota non trovata: {norm}") from exc
            raise
        if hasattr(blob, "reload") and getattr(blob, "generation", None) is None:
            blob.reload()
        return self._to_stored_note(norm, blob, content)

    def create_note(self, path: str, content: str) -> StoredNote:
        norm = normalize_note_path(path)
        blob = self._bucket.blob(self._blob_name(norm))
        try:
            blob.upload_from_string(
                content,
                content_type="text/markdown; charset=utf-8",
                if_generation_match=0,
            )
        except Exception as exc:
            if _is_precondition_failed(exc):
                current_etag = self._safe_current_etag(norm)
                raise WikiConflictError(
                    f"Una nota esiste già in '{norm}'.",
                    current_etag=current_etag,
                ) from exc
            raise
        return self._to_stored_note(norm, blob, content)

    def write_note(self, path: str, content: str, expected_etag: str | None = None) -> StoredNote:
        norm = normalize_note_path(path)
        blob = self._bucket.blob(self._blob_name(norm))
        kwargs: dict[str, Any] = {"content_type": "text/markdown; charset=utf-8"}
        if expected_etag is not None:
            try:
                kwargs["if_generation_match"] = int(expected_etag)
            except ValueError as exc:
                raise WikiConflictError(
                    "La nota è stata modificata da un'altra sessione.",
                    current_etag=self._safe_current_etag(norm),
                ) from exc
        try:
            blob.upload_from_string(content, **kwargs)
        except Exception as exc:
            if _is_precondition_failed(exc):
                raise WikiConflictError(
                    "La nota è stata modificata da un'altra sessione.",
                    current_etag=self._safe_current_etag(norm),
                ) from exc
            raise
        return self._to_stored_note(norm, blob, content)

    def move_note(self, source_path: str, destination_path: str) -> StoredNote:
        src = normalize_note_path(source_path)
        dst = normalize_note_path(destination_path)
        src_blob = self._bucket.blob(self._blob_name(src))
        if not src_blob.exists():
            raise WikiNotFoundError(f"Nota non trovata: {src}")
        if src == dst:
            return self.read_note(src)
        dst_blob_name = self._blob_name(dst)
        dst_blob = self._bucket.blob(dst_blob_name)
        if dst_blob.exists():
            raise WikiConflictError(
                f"Una nota esiste già in '{dst}'.",
                current_etag=self._safe_current_etag(dst),
            )
        self._bucket.copy_blob(src_blob, self._bucket, dst_blob_name)
        src_blob.delete()
        return self.read_note(dst)

    def delete_note(self, path: str) -> None:
        norm = normalize_note_path(path)
        blob = self._bucket.blob(self._blob_name(norm))
        try:
            blob.delete()
        except Exception as exc:
            if _is_not_found(exc):
                raise WikiNotFoundError(f"Nota non trovata: {norm}") from exc
            raise

    def create_folder(self, folder_path: str) -> None:
        norm = normalize_folder_path(folder_path)
        marker = self._bucket.blob(self._blob_name(f"{norm}/{KEEP_MARKER}"))
        if not marker.exists():
            marker.upload_from_string("", content_type="text/plain; charset=utf-8")

    def move_folder(self, source_folder: str, destination_folder: str) -> list[tuple[str, str]]:
        src = normalize_folder_path(source_folder)
        dst = normalize_folder_path(destination_folder)
        if src == DAILY_FOLDER:
            raise WikiValidationError("La cartella 'daily' non può essere spostata o rinominata.")
        if dst == src or dst.startswith(f"{src}/"):
            raise WikiValidationError("Impossibile spostare una cartella dentro sé stessa.")

        src_prefix = self._blob_name(f"{src}/")
        dst_prefix = self._blob_name(f"{dst}/")
        blobs = list(self._bucket.list_blobs(prefix=src_prefix))
        if not blobs:
            raise WikiNotFoundError(f"Cartella non trovata: {src}")
        if list(self._bucket.list_blobs(prefix=dst_prefix)):
            raise WikiConflictError(f"Una cartella esiste già in '{dst}'.")

        moved_notes: list[tuple[str, str]] = []
        for blob in blobs:
            rel_old = self._strip_prefix(blob.name)
            if not rel_old:
                continue
            rel_inside = rel_old[len(src) + 1 :]
            rel_new = f"{dst}/{rel_inside}"
            self._bucket.copy_blob(blob, self._bucket, self._blob_name(rel_new))
            blob.delete()
            if rel_old.endswith(".md"):
                moved_notes.append((rel_old, rel_new))
        return moved_notes

    def delete_folder(self, folder_path: str) -> list[str]:
        norm = normalize_folder_path(folder_path)
        if norm == DAILY_FOLDER:
            raise WikiValidationError("La cartella 'daily' non può essere eliminata.")
        src_prefix = self._blob_name(f"{norm}/")
        blobs = list(self._bucket.list_blobs(prefix=src_prefix))
        if not blobs:
            raise WikiNotFoundError(f"Cartella non trovata: {norm}")
        deleted_notes: list[str] = []
        for blob in blobs:
            rel = self._strip_prefix(blob.name)
            if rel and rel.endswith(".md"):
                deleted_notes.append(rel)
            blob.delete()
        return deleted_notes

    def note_exists(self, path: str) -> bool:
        norm = normalize_note_path(path)
        return bool(self._bucket.blob(self._blob_name(norm)).exists())

    def folder_exists(self, folder_path: str) -> bool:
        norm = normalize_folder_path(folder_path)
        prefix = self._blob_name(f"{norm}/")
        return bool(list(self._bucket.list_blobs(prefix=prefix)))

    def delete_user_namespace(self) -> None:
        if not self.prefix:
            return
        for blob in self._bucket.list_blobs(prefix=f"{self.prefix}/"):
            blob.delete()

    def _safe_current_etag(self, norm_path: str) -> str | None:
        blob = self._bucket.blob(self._blob_name(norm_path))
        try:
            if hasattr(blob, "reload"):
                blob.reload()
            gen = getattr(blob, "generation", None)
            return str(gen) if gen is not None else None
        except Exception:
            return None


def get_wiki_storage(user_id: uuid.UUID | str | None = None) -> WikiStorageBackend:
    """Return configured wiki storage backend (local or GCS), namespaced per user_id."""
    backend = settings.wiki_storage_backend.strip().lower()
    if backend == "gcs":
        base_prefix = settings.wiki_gcs_prefix.strip().strip("/")
        if user_id is not None:
            prefix = f"{base_prefix}/users/{user_id}" if base_prefix else f"users/{user_id}"
        else:
            prefix = base_prefix
        return GCSWikiStorage(
            bucket_name=settings.wiki_gcs_bucket,
            prefix=prefix,
        )
    if backend != "local":
        raise WikiValidationError(f"Backend wiki storage non supportato: '{backend}'")
    base_dir = Path(settings.wiki_local_dir)
    if user_id is not None:
        base_dir = base_dir / "users" / str(user_id)
    return LocalWikiStorage(base_dir)
