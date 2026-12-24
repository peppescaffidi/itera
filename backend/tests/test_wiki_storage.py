from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest

from app.core.config import settings
from app.services.wiki_storage import (
    GCSWikiStorage,
    LocalWikiStorage,
    WikiConflictError,
    WikiNotFoundError,
    WikiValidationError,
    get_wiki_storage,
    normalize_folder_path,
    normalize_note_path,
)


class PreconditionFailed(Exception):
    pass


class NotFound(Exception):
    pass


class FakeGCSBlob:
    def __init__(self, bucket: FakeGCSBucket, name: str) -> None:
        self._bucket = bucket
        self.name = name
        self.generation: int | None = None
        self.updated: datetime | None = None

    def exists(self) -> bool:
        return self.name in self._bucket.objects

    def reload(self) -> None:
        if self.name not in self._bucket.objects:
            raise NotFound(f"Missing {self.name}")
        _, gen, updated = self._bucket.objects[self.name]
        self.generation = gen
        self.updated = updated

    def download_as_text(self, encoding: str = "utf-8") -> str:
        if self.name not in self._bucket.objects:
            raise NotFound(f"Missing {self.name}")
        data, gen, updated = self._bucket.objects[self.name]
        self.generation = gen
        self.updated = updated
        return data

    def upload_from_string(
        self,
        data: str,
        content_type: str = "text/plain",
        if_generation_match: int | None = None,
    ) -> None:
        current = self._bucket.objects.get(self.name)
        current_gen = current[1] if current is not None else 0
        if if_generation_match is not None and current_gen != if_generation_match:
            raise PreconditionFailed(
                f"Expected generation {if_generation_match}, got {current_gen}"
            )
        next_gen = current_gen + 1
        now = datetime.now(UTC)
        self._bucket.objects[self.name] = (data, next_gen, now)
        self.generation = next_gen
        self.updated = now

    def delete(self) -> None:
        if self.name not in self._bucket.objects:
            raise NotFound(f"Missing {self.name}")
        del self._bucket.objects[self.name]


class FakeGCSBucket:
    def __init__(self, name: str) -> None:
        self.name = name
        self.objects: dict[str, tuple[str, int, datetime]] = {}

    def blob(self, name: str) -> FakeGCSBlob:
        blob = FakeGCSBlob(self, name)
        if name in self.objects:
            _, gen, updated = self.objects[name]
            blob.generation = gen
            blob.updated = updated
        return blob

    def list_blobs(self, prefix: str | None = None) -> list[FakeGCSBlob]:
        out: list[FakeGCSBlob] = []
        for obj_name in sorted(self.objects.keys()):
            if prefix is None or obj_name.startswith(prefix):
                out.append(self.blob(obj_name))
        return out

    def copy_blob(self, source_blob: FakeGCSBlob, dest_bucket: FakeGCSBucket, new_name: str) -> Any:
        if source_blob.name not in self.objects:
            raise NotFound(source_blob.name)
        data, _, _ = self.objects[source_blob.name]
        dst = dest_bucket.blob(new_name)
        dst.upload_from_string(data)
        return dst


class FakeGCSClient:
    def __init__(self) -> None:
        self.buckets: dict[str, FakeGCSBucket] = {}

    def bucket(self, name: str) -> FakeGCSBucket:
        if name not in self.buckets:
            self.buckets[name] = FakeGCSBucket(name)
        return self.buckets[name]


class TestPathValidation:
    def test_normalize_note_path_valid(self) -> None:
        assert normalize_note_path("/projects/Alpha.md") == "projects/Alpha.md"
        assert normalize_note_path("  note.md  ") == "note.md"

    @pytest.mark.parametrize(
        "bad_path",
        [
            "",
            "   ",
            "/",
            "notes.txt",
            "notes.MD",
            ".md",
            "../secret.md",
            "folder/../../escape.md",
            "folder/./note.md",
            "folder\\note.md",
            "folder/.keep",
            "folder/note\x00.md",
            "folder//note.md",
            "folder/.../note.md",
        ],
    )
    def test_normalize_note_path_rejects_invalid(self, bad_path: str) -> None:
        with pytest.raises(WikiValidationError):
            normalize_note_path(bad_path)

    def test_non_md_message(self) -> None:
        with pytest.raises(
            WikiValidationError, match=r"Solo file Markdown \(\.md\) sono supportati"
        ):
            normalize_note_path("docs/readme.txt")

    def test_normalize_folder_path(self) -> None:
        assert normalize_folder_path("/projects/2026/") == "projects/2026"
        with pytest.raises(WikiValidationError):
            normalize_folder_path("../escape")
        with pytest.raises(WikiValidationError):
            normalize_folder_path(".keep")


class TestLocalWikiStorage:
    def test_crud_and_optimistic_lock(self, tmp_path: Path) -> None:
        storage = LocalWikiStorage(tmp_path / "wiki")
        assert storage.list_all().files == []
        assert storage.list_all().folders == []

        created = storage.create_note("projects/alpha.md", "# Alpha\n")
        assert created.path == "projects/alpha.md"
        assert storage.note_exists("projects/alpha.md")

        with pytest.raises(WikiConflictError) as exc_info:
            storage.create_note("projects/alpha.md", "duplicate")
        assert exc_info.value.current_etag == created.etag

        read = storage.read_note("projects/alpha.md")
        assert read.content == "# Alpha\n"
        assert read.etag == created.etag

        updated = storage.write_note(
            "projects/alpha.md", "# Alpha v2\n", expected_etag=created.etag
        )
        assert updated.etag != created.etag

        with pytest.raises(WikiConflictError) as conflict:
            storage.write_note("projects/alpha.md", "stale write", expected_etag=created.etag)
        assert conflict.value.current_etag == updated.etag

        moved = storage.move_note("projects/alpha.md", "archive/alpha-old.md")
        assert moved.path == "archive/alpha-old.md"
        assert not storage.note_exists("projects/alpha.md")
        assert storage.note_exists("archive/alpha-old.md")

        storage.delete_note("archive/alpha-old.md")
        assert not storage.note_exists("archive/alpha-old.md")
        with pytest.raises(WikiNotFoundError):
            storage.read_note("archive/alpha-old.md")

    def test_folders_and_daily_protection(self, tmp_path: Path) -> None:
        storage = LocalWikiStorage(tmp_path / "wiki")
        storage.create_folder("ideas/empty")
        assert storage.folder_exists("ideas/empty")
        listing = storage.list_all()
        assert "ideas" in listing.folders
        assert "ideas/empty" in listing.folders
        assert listing.files == []

        storage.create_note("ideas/empty/note1.md", "hello")
        moved_pairs = storage.move_folder("ideas", "concepts")
        assert moved_pairs == [("ideas/empty/note1.md", "concepts/empty/note1.md")]
        assert storage.folder_exists("concepts/empty")
        assert not storage.folder_exists("ideas")

        with pytest.raises(WikiValidationError):
            storage.move_folder("concepts", "concepts/sub")

        storage.create_folder("daily")
        with pytest.raises(WikiValidationError):
            storage.move_folder("daily", "journal")
        with pytest.raises(WikiValidationError):
            storage.delete_folder("daily")

        deleted = storage.delete_folder("concepts")
        assert deleted == ["concepts/empty/note1.md"]
        assert not storage.folder_exists("concepts")


class TestGCSWikiStorage:
    def test_gcs_crud_prefix_and_locking(self) -> None:
        client = FakeGCSClient()
        storage = GCSWikiStorage("my-bucket", prefix="vault/prod", client=client)

        created = storage.create_note("projects/plan.md", "# Plan\n")
        assert created.etag == "1"
        assert storage.note_exists("projects/plan.md")

        with pytest.raises(WikiConflictError) as dup:
            storage.create_note("projects/plan.md", "dup")
        assert dup.value.current_etag == "1"

        updated = storage.write_note("projects/plan.md", "# Plan v2\n", expected_etag="1")
        assert updated.etag == "2"

        with pytest.raises(WikiConflictError) as conflict:
            storage.write_note("projects/plan.md", "stale", expected_etag="1")
        assert conflict.value.current_etag == "2"

        with pytest.raises(WikiConflictError):
            storage.write_note("projects/plan.md", "bad-etag", expected_etag="not-an-int")

        storage.create_folder("empty_dir")
        listing = storage.list_all()
        assert "empty_dir" in listing.folders
        assert "projects" in listing.folders
        assert listing.files == ["projects/plan.md"]

        moved = storage.move_note("projects/plan.md", "notes/plan.md")
        assert moved.path == "notes/plan.md"
        assert not storage.note_exists("projects/plan.md")

        moved_folder = storage.move_folder("notes", "archive")
        assert moved_folder == [("notes/plan.md", "archive/plan.md")]
        assert storage.folder_exists("archive")

        with pytest.raises(WikiValidationError):
            storage.delete_folder("daily")
        with pytest.raises(WikiValidationError):
            storage.move_folder("daily", "other")

        deleted = storage.delete_folder("archive")
        assert deleted == ["archive/plan.md"]

        with pytest.raises(WikiNotFoundError):
            storage.read_note("archive/plan.md")

    def test_factory_validation(self, monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
        monkeypatch.setattr(settings, "wiki_storage_backend", "local")
        monkeypatch.setattr(settings, "wiki_local_dir", str(tmp_path / "local"))
        assert isinstance(get_wiki_storage(), LocalWikiStorage)

        monkeypatch.setattr(settings, "wiki_storage_backend", "gcs")
        monkeypatch.setattr(settings, "wiki_gcs_bucket", "")
        with pytest.raises(WikiValidationError):
            get_wiki_storage()

        monkeypatch.setattr(settings, "wiki_storage_backend", "s3")
        with pytest.raises(WikiValidationError):
            get_wiki_storage()
