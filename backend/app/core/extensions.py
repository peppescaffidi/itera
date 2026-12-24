from __future__ import annotations

import importlib
import importlib.metadata
import os
from collections.abc import Callable
from typing import TYPE_CHECKING, Any

from fastapi import APIRouter, Request
from sqlalchemy.orm import Session

if TYPE_CHECKING:
    from app.models.user import User

AuthProviderFn = Callable[[Request, Session], "User"]
StartupValidatorFn = Callable[[], None]
McpRegistrarFn = Callable[[Any, list[str]], None]
TaskQueryOptionFactory = Callable[[], Any]
TaskSerializerFn = Callable[[Any], dict[str, Any]]
RecurringTaskCloneHookFn = Callable[[Session, Any, Any], None]

_auth_provider: AuthProviderFn | None = None
_startup_validator: StartupValidatorFn | None = None
_extra_routers: list[tuple[APIRouter, bool]] = []
_mcp_registrars: list[McpRegistrarFn] = []
_task_query_options: list[TaskQueryOptionFactory] = []
_task_serializers: list[TaskSerializerFn] = []
_recurring_task_clone_hooks: list[RecurringTaskCloneHookFn] = []
_loaded_extension_keys: set[str] = set()


def register_auth_provider(
    auth_fn: AuthProviderFn,
    startup_validator: StartupValidatorFn | None = None,
) -> None:
    """Register an extension authentication provider and optional startup validator."""
    global _auth_provider, _startup_validator
    _auth_provider = auth_fn
    _startup_validator = startup_validator


def get_auth_provider() -> AuthProviderFn | None:
    """Return the registered extension authentication provider, if any."""
    return _auth_provider


def get_startup_validator() -> StartupValidatorFn | None:
    """Return the registered extension startup security validator, if any."""
    return _startup_validator


def register_router(router: APIRouter, *, public: bool = False) -> None:
    """Register an additional FastAPI router for inclusion on API v1 (idempotent)."""
    entry = (router, public)
    if entry not in _extra_routers:
        _extra_routers.append(entry)


def get_registered_routers(*, public: bool) -> list[APIRouter]:
    """Return registered routers filtered by public/authenticated visibility."""
    return [router for router, is_public in _extra_routers if is_public == public]


def register_mcp_registrar(fn: McpRegistrarFn) -> None:
    """Register a callback to attach additional MCP tools to the server (idempotent)."""
    if fn not in _mcp_registrars:
        _mcp_registrars.append(fn)


def get_mcp_registrars() -> list[McpRegistrarFn]:
    """Return all registered MCP tool registrar callbacks."""
    return list(_mcp_registrars)


def register_task_query_option(option_factory: TaskQueryOptionFactory) -> None:
    """Register a SQLAlchemy loader option factory for Task queries (idempotent)."""
    if option_factory not in _task_query_options:
        _task_query_options.append(option_factory)


def get_task_query_options() -> list[Any]:
    """Instantiate and return all registered Task query loader options."""
    return [factory() for factory in _task_query_options]


def register_task_serializer(fn: TaskSerializerFn) -> None:
    """Register a serializer returning extra fields merged into TaskOut (idempotent)."""
    if fn not in _task_serializers:
        _task_serializers.append(fn)


def get_task_extra_fields(task: Any) -> dict[str, Any]:
    """Collect extra serialized fields for a Task from all registered serializers."""
    extra: dict[str, Any] = {}
    for serializer in _task_serializers:
        extra.update(serializer(task))
    return extra


def register_recurring_task_clone_hook(fn: RecurringTaskCloneHookFn) -> None:
    """Register a hook invoked when cloning a recurring task (idempotent)."""
    if fn not in _recurring_task_clone_hooks:
        _recurring_task_clone_hooks.append(fn)


def run_recurring_task_clone_hooks(db: Session, source_task: Any, next_task: Any) -> None:
    """Run all registered recurring task clone hooks."""
    for hook in _recurring_task_clone_hooks:
        hook(db, source_task, next_task)


def _invoke_register_once(register_fn: Callable[[], None]) -> None:
    """Invoke a register callable at most once across entry points and env module lists."""
    canonical_key = f"{getattr(register_fn, '__module__', '')}.{getattr(register_fn, '__qualname__', id(register_fn))}"
    if canonical_key in _loaded_extension_keys:
        return
    _loaded_extension_keys.add(canonical_key)
    register_fn()


def load_extensions() -> None:
    """Idempotently load extensions from entry points and ITERA_EXTENSION_MODULES."""
    for ep in importlib.metadata.entry_points(group="itera.extensions"):
        ep_key = f"ep:{ep.name}:{ep.value}"
        if ep_key in _loaded_extension_keys:
            continue
        _loaded_extension_keys.add(ep_key)
        register_fn = ep.load()
        if callable(register_fn):
            _invoke_register_once(register_fn)

    raw_modules = os.environ.get("ITERA_EXTENSION_MODULES", "")
    for item in raw_modules.split(","):
        mod_name = item.strip()
        if not mod_name:
            continue
        mod_key = f"mod:{mod_name}"
        if mod_key in _loaded_extension_keys:
            continue
        _loaded_extension_keys.add(mod_key)
        mod = importlib.import_module(mod_name)
        register_fn = getattr(mod, "register", None)
        if callable(register_fn):
            _invoke_register_once(register_fn)


def reset_extensions() -> None:
    """Clear all registered extension hooks (intended for unit tests)."""
    global _auth_provider, _startup_validator
    _auth_provider = None
    _startup_validator = None
    _extra_routers.clear()
    _mcp_registrars.clear()
    _task_query_options.clear()
    _task_serializers.clear()
    _recurring_task_clone_hooks.clear()
    _loaded_extension_keys.clear()
