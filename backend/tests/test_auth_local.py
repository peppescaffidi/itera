from __future__ import annotations

import pytest
from fastapi import HTTPException, status
from fastapi.testclient import TestClient

from app.core import auth as core_auth
from app.core import extensions
from app.models.task import Task


def test_local_auth_me_returns_dev_local(client: TestClient) -> None:
    res = client.get("/api/v1/auth/me")
    assert res.status_code == 200
    body = res.json()
    assert body["email"] == "dev@local"
    assert body["display_name"] in {"Local Developer", "Local User"}
    assert body["user_id"]

    areas = client.get("/api/v1/areas").json()
    assert {a["slug"] for a in areas} == {"home", "lavoro", "studio"}


def test_extension_auth_provider_and_startup_validator_hooks(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    def _reject(_request, _db):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Custom auth required",
        )

    called = {"validator": False}

    def _validator() -> None:
        called["validator"] = True

    monkeypatch.setattr(extensions, "_auth_provider", _reject)
    monkeypatch.setattr(extensions, "_startup_validator", _validator)

    core_auth.validate_startup_security()
    assert called["validator"] is True

    res = client.get("/api/v1/auth/me")
    assert res.status_code == 401
    assert res.json()["detail"] == "Custom auth required"


def test_extension_task_serializer_and_clone_hooks(
    client: TestClient, db_session, monkeypatch: pytest.MonkeyPatch
) -> None:
    cloned: list[tuple[str, str]] = []

    monkeypatch.setattr(
        extensions,
        "_task_serializers",
        [*extensions._task_serializers, lambda task: {"custom_badge": f"badge:{task.title}"}],
    )
    monkeypatch.setattr(
        extensions,
        "_recurring_task_clone_hooks",
        [
            *extensions._recurring_task_clone_hooks,
            lambda _db, src, nxt: cloned.append((src.title, nxt.title)),
        ],
    )

    create_res = client.post(
        "/api/v1/tasks",
        json={
            "title": "Daily Hook Task",
            "due_date": "2026-12-24",
            "recurrence_rule": {"frequency": "daily", "interval": 1},
        },
    )
    assert create_res.status_code == 201
    created = create_res.json()
    assert created["custom_badge"] == "badge:Daily Hook Task"

    complete_res = client.post(f"/api/v1/tasks/{created['id']}/complete")
    assert complete_res.status_code == 200
    assert cloned == [("Daily Hook Task", "Daily Hook Task")]
    assert db_session.query(Task).count() == 2
