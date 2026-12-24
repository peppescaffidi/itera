from collections.abc import Generator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

import app.main as app_main
from app.core.config import settings
from app.core.database import Base, clear_rls_user_context, get_db, set_rls_user_context
from app.main import app
from app.models.user import User
from app.services.seed import seed_default_areas


@pytest.fixture
def db_session(monkeypatch: pytest.MonkeyPatch) -> Generator[Session, None, None]:
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )

    @event.listens_for(engine, "connect")
    def _set_sqlite_pragma(dbapi_connection, _connection_record):
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()

    Base.metadata.create_all(bind=engine)
    TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    monkeypatch.setattr(app_main, "SessionLocal", TestingSessionLocal)
    db = TestingSessionLocal()
    dev_user = User(email="dev@local", display_name="Local Developer", is_active=True)
    db.add(dev_user)
    db.commit()
    db.refresh(dev_user)
    set_rls_user_context(db, dev_user.id)
    seed_default_areas(db, dev_user.id)
    try:
        yield db
    finally:
        clear_rls_user_context(db)
        db.close()
        Base.metadata.drop_all(bind=engine)
        engine.dispose()


@pytest.fixture
def client(
    db_session: Session, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> Generator[TestClient, None, None]:
    monkeypatch.setattr("app.core.extensions._auth_provider", None)
    monkeypatch.setattr("app.core.extensions._startup_validator", None)
    monkeypatch.setattr(settings, "wiki_storage_backend", "local")
    monkeypatch.setattr(settings, "wiki_local_dir", str(tmp_path / "wiki"))

    def _override_get_db() -> Generator[Session, None, None]:
        yield db_session

    app.dependency_overrides[get_db] = _override_get_db
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()
