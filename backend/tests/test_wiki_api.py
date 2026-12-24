from __future__ import annotations

import uuid
from datetime import timedelta

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.core.database import get_current_user_id

from app.models.area import Area
from app.models.project import Project
from app.models.task import Task, TaskStatus
from app.services.task_completion import today_local
from app.services.wiki_daily import daily_note_path
from app.services.wiki_storage import get_wiki_storage


def test_tree_pins_daily_first_and_creates_today(
    client: TestClient, db_session: Session
) -> None:
    today = today_local()
    yesterday = today - timedelta(days=1)

    storage = get_wiki_storage(get_current_user_id(db_session))
    storage.create_note(daily_note_path(yesterday), "### Note personali\nIeri\n")
    storage.create_note("alpha/one.md", "# One\n")
    storage.create_folder("zeta")

    resp = client.get("/api/v1/wiki/tree")
    assert resp.status_code == 200
    data = resp.json()
    assert data["today_daily_path"] == daily_note_path(today)
    root_names = [node["name"] for node in data["tree"]]
    assert root_names[0] == "daily"
    assert root_names[1:] == ["alpha", "zeta"]

    daily_node = data["tree"][0]
    daily_files = [child["name"] for child in daily_node["children"]]
    assert daily_files == [f"{today.isoformat()}.md", f"{yesterday.isoformat()}.md"]


def test_notes_crud_conflict_and_backlinks(client: TestClient) -> None:
    bad = client.post("/api/v1/wiki/notes", json={"path": "notes/file.txt", "content": "x"})
    assert bad.status_code == 400

    c1 = client.post(
        "/api/v1/wiki/notes",
        json={"path": "projects/plan.md", "content": "# Plan\n#planning\n"},
    )
    assert c1.status_code == 201
    etag_v1 = c1.json()["etag"]
    assert c1.json()["title"] == "Plan"
    assert c1.json()["tags"] == ["planning"]

    c2 = client.post(
        "/api/v1/wiki/notes",
        json={"path": "notes/index.md", "content": "# Index\nVedi [[plan]] e [[nonexistent]]"},
    )
    assert c2.status_code == 201

    get_plan = client.get("/api/v1/wiki/notes", params={"path": "projects/plan.md"})
    assert get_plan.status_code == 200
    assert get_plan.json()["backlinks"] == [{"path": "notes/index.md", "title": "Index"}]

    # Optimistic locking conflict
    conflict = client.put(
        "/api/v1/wiki/notes",
        json={"path": "projects/plan.md", "content": "v2", "expected_etag": "wrong-etag"},
    )
    assert conflict.status_code == 409
    assert conflict.json()["detail"]["current_etag"] == etag_v1

    saved = client.put(
        "/api/v1/wiki/notes",
        json={
            "path": "projects/plan.md",
            "content": "# Plan v2\n",
            "expected_etag": etag_v1,
        },
    )
    assert saved.status_code == 200
    assert saved.json()["etag"] != etag_v1

    # Move note and rewrite wikilinks
    moved = client.patch(
        "/api/v1/wiki/notes/move",
        json={
            "source_path": "projects/plan.md",
            "destination_path": "archive/plan-2026.md",
            "update_wikilinks": True,
        },
    )
    assert moved.status_code == 200
    assert moved.json()["path"] == "archive/plan-2026.md"

    idx = client.get("/api/v1/wiki/notes", params={"path": "notes/index.md"})
    assert "[[archive/plan-2026]]" in idx.json()["content"]

    deleted = client.delete("/api/v1/wiki/notes", params={"path": "archive/plan-2026.md"})
    assert deleted.status_code == 204
    missing = client.get("/api/v1/wiki/notes", params={"path": "archive/plan-2026.md"})
    assert missing.status_code == 404


def test_daily_today_and_bidirectional_toggle_on_put(
    client: TestClient, db_session: Session
) -> None:
    today = today_local()
    task = Task(title="Scrivere test", status=TaskStatus.ACTIVE.value, due_date=today)
    db_session.add(task)
    db_session.commit()

    resp = client.post("/api/v1/wiki/daily/today")
    assert resp.status_code == 200
    note = resp.json()
    assert note["is_daily"] is True
    assert note["is_today_daily"] is True
    assert f"- [ ] Scrivere test <!-- task:{task.id} -->" in note["content"]

    updated_content = note["content"].replace(
        f"- [ ] Scrivere test <!-- task:{task.id} -->",
        f"- [x] Scrivere test <!-- task:{task.id} -->",
    ) + "\nAppunto personale del giorno.\n"
    put_resp = client.put(
        "/api/v1/wiki/notes",
        json={"path": note["path"], "content": updated_content},
    )
    assert put_resp.status_code == 200
    assert put_resp.json()["toggled_task_ids"] == [str(task.id)]
    assert "Appunto personale del giorno." in put_resp.json()["content"]
    assert f"- [x] Scrivere test <!-- task:{task.id} -->" in put_resp.json()["content"]

    db_session.refresh(task)
    assert task.status == TaskStatus.DONE.value


def test_folders_and_daily_guard(client: TestClient) -> None:
    client.get("/api/v1/wiki/tree")

    created = client.post("/api/v1/wiki/folders", json={"path": "areas/health"})
    assert created.status_code == 201
    assert created.json() == {"path": "areas/health", "name": "health"}

    moved = client.patch(
        "/api/v1/wiki/folders/move",
        json={"source_path": "areas/health", "destination_path": "areas/wellness"},
    )
    assert moved.status_code == 200
    assert moved.json() == {"path": "areas/wellness", "name": "wellness"}

    blocked_move = client.patch(
        "/api/v1/wiki/folders/move",
        json={"source_path": "daily", "destination_path": "journal"},
    )
    assert blocked_move.status_code == 400

    blocked_delete = client.delete("/api/v1/wiki/folders", params={"path": "daily"})
    assert blocked_delete.status_code == 400

    deleted = client.delete("/api/v1/wiki/folders", params={"path": "areas/wellness"})
    assert deleted.status_code == 204


def test_entity_links_crud_move_and_by_entity(client: TestClient, db_session: Session) -> None:
    area = db_session.query(Area).first()
    assert area is not None
    project = Project(area_id=area.id, name="Launch Wiki")
    db_session.add(project)
    db_session.commit()

    client.post("/api/v1/wiki/notes", json={"path": "specs/wiki.md", "content": "# Wiki Spec\n"})

    bad_entity = client.post(
        "/api/v1/wiki/notes/links",
        json={
            "note_path": "specs/wiki.md",
            "entity_type": "project",
            "entity_id": str(uuid.uuid4()),
        },
    )
    assert bad_entity.status_code == 404

    link_resp = client.post(
        "/api/v1/wiki/notes/links",
        json={
            "note_path": "specs/wiki.md",
            "entity_type": "project",
            "entity_id": str(project.id),
        },
    )
    assert link_resp.status_code == 201
    link_id = link_resp.json()["id"]
    assert link_resp.json()["entity_title"] == "Launch Wiki"

    # Duplicate returns existing link
    dup_resp = client.post(
        "/api/v1/wiki/notes/links",
        json={
            "note_path": "specs/wiki.md",
            "entity_type": "project",
            "entity_id": str(project.id),
        },
    )
    assert dup_resp.status_code == 201
    assert dup_resp.json()["id"] == link_id

    # Move note preserves entity link on new path
    client.patch(
        "/api/v1/wiki/notes/move",
        json={
            "source_path": "specs/wiki.md",
            "destination_path": "specs/wiki-v2.md",
        },
    )

    by_entity = client.get(
        "/api/v1/wiki/links/by-entity",
        params={"entity_type": "project", "entity_id": str(project.id)},
    )
    assert by_entity.status_code == 200
    assert len(by_entity.json()) == 1
    assert by_entity.json()[0]["note_path"] == "specs/wiki-v2.md"

    del_link = client.delete(f"/api/v1/wiki/notes/links/{link_id}")
    assert del_link.status_code == 204
    empty = client.get(
        "/api/v1/wiki/links/by-entity",
        params={"entity_type": "project", "entity_id": str(project.id)},
    )
    assert empty.status_code == 200
    assert empty.json() == []
