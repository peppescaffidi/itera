from __future__ import annotations

import uuid
from collections.abc import Generator
from contextvars import ContextVar

from sqlalchemy import ForeignKey, Uuid, create_engine, event, text
from sqlalchemy.orm import (
    DeclarativeBase,
    Mapped,
    Session,
    mapped_column,
    sessionmaker,
    with_loader_criteria,
)

from app.core.config import settings


class Base(DeclarativeBase):
    """Base class for all SQLAlchemy models."""


class TenantScopedMixin:
    """Mixin adding non-null user_id FK to users.id for multi-tenant isolation & RLS."""

    user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )


def normalize_database_url(database_url: str) -> str:
    """Normalize plain postgres(ql):// URLs to use the installed psycopg v3 driver."""
    if database_url.startswith("postgres://"):
        return "postgresql+psycopg://" + database_url[len("postgres://") :]
    if database_url.startswith("postgresql://"):
        return "postgresql+psycopg://" + database_url[len("postgresql://") :]
    return database_url


def create_db_engine(database_url: str):
    """Create a SQLAlchemy engine configured for PostgreSQL or SQLite."""
    normalized_url = normalize_database_url(database_url)
    connect_args = {"check_same_thread": False} if normalized_url.startswith("sqlite") else {}
    engine = create_engine(normalized_url, connect_args=connect_args, pool_pre_ping=True)

    if normalized_url.startswith("sqlite"):

        @event.listens_for(engine, "connect")
        def _set_sqlite_pragma(dbapi_connection, _connection_record):
            cursor = dbapi_connection.cursor()
            cursor.execute("PRAGMA foreign_keys=ON")
            cursor.close()

    return engine


engine = create_db_engine(settings.database_url)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


_active_user_id: ContextVar[uuid.UUID | None] = ContextVar("_active_user_id", default=None)


def get_active_user_id() -> uuid.UUID | None:
    """Return the active tenant user_id from the current async/thread context."""
    return _active_user_id.get()


def get_current_user_id(db: Session) -> uuid.UUID | None:
    """Return the active tenant user_id bound to this SQLAlchemy session, if any."""
    uid = db.info.get("user_id")
    if isinstance(uid, uuid.UUID):
        return uid
    if isinstance(uid, str) and uid:
        return uuid.UUID(uid)
    return None


def set_rls_user_context(db: Session, user_id: uuid.UUID) -> None:
    """Bind user_id to the session and set PostgreSQL app.current_user_id for RLS."""
    db.info["user_id"] = user_id
    _active_user_id.set(user_id)
    bind = db.get_bind()
    if bind is not None and bind.dialect.name == "postgresql" and db.in_transaction():
        db.execute(
            text("SELECT set_config('app.current_user_id', :uid, true)"),
            {"uid": str(user_id)},
        )


def clear_rls_user_context(db: Session) -> None:
    """Clear the active tenant user_id from the session."""
    db.info.pop("user_id", None)
    _active_user_id.set(None)
    bind = db.get_bind()
    if bind is not None and bind.dialect.name == "postgresql" and db.in_transaction():
        db.execute(text("SELECT set_config('app.current_user_id', '', true)"))


@event.listens_for(Session, "after_begin")
def _apply_rls_on_begin(session: Session, _transaction, connection) -> None:
    """Re-apply PostgreSQL SET LOCAL app.current_user_id whenever a new transaction begins."""
    uid = session.info.get("user_id")
    if uid is not None and connection.dialect.name == "postgresql":
        connection.execute(
            text("SELECT set_config('app.current_user_id', :uid, true)"),
            {"uid": str(uid)},
        )


@event.listens_for(Session, "before_flush")
def _populate_tenant_user_id(session: Session, _flush_context, _instances) -> None:
    """Auto-populate user_id on newly added TenantScopedMixin objects."""
    uid = get_current_user_id(session)
    if uid is None:
        return
    for obj in session.new:
        if isinstance(obj, TenantScopedMixin) and obj.user_id is None:
            obj.user_id = uid


@event.listens_for(Session, "do_orm_execute")
def _enforce_tenant_filter(execute_state) -> None:
    """Apply automatic user_id filtering on ORM SELECT/UPDATE/DELETE queries."""
    if execute_state.execution_options.get("skip_tenant_filter", False):
        return
    uid = get_current_user_id(execute_state.session)
    if uid is None:
        return

    if execute_state.is_select:
        execute_state.statement = execute_state.statement.options(
            with_loader_criteria(
                TenantScopedMixin,
                lambda cls: cls.user_id == uid,
                include_aliases=True,
            )
        )
    elif execute_state.is_update or execute_state.is_delete:
        mapper = execute_state.bind_mapper
        if mapper is not None and issubclass(mapper.class_, TenantScopedMixin):
            execute_state.statement = execute_state.statement.where(
                mapper.class_.user_id == uid
            )


def get_db() -> Generator[Session, None, None]:
    """Yield a database session per request."""
    db = SessionLocal()
    try:
        yield db
    finally:
        _active_user_id.set(None)
        db.close()
