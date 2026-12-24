from __future__ import annotations

import uuid
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.database import get_current_user_id
from app.models.settings_ai import AppSetting


def _resolve_user_id(db: Session, user_id: uuid.UUID | None = None) -> uuid.UUID:
    uid = user_id or get_current_user_id(db)
    if uid is None:
        raise RuntimeError("No active user_id bound to database session")
    return uid


def get_user_setting(
    db: Session, key: str, *, user_id: uuid.UUID | None = None
) -> dict[str, Any] | None:
    """Fetch a JSON setting dict for the active (or specified) user."""
    uid = _resolve_user_id(db, user_id)
    row = db.scalar(
        select(AppSetting).where(AppSetting.user_id == uid, AppSetting.key == key)
    )
    if row is None or not isinstance(row.value, dict):
        return None
    return row.value


def set_user_setting(
    db: Session,
    key: str,
    value: dict[str, Any],
    *,
    user_id: uuid.UUID | None = None,
    commit: bool = False,
) -> AppSetting:
    """Upsert a JSON setting dict for the active (or specified) user."""
    uid = _resolve_user_id(db, user_id)
    row = db.scalar(
        select(AppSetting).where(AppSetting.user_id == uid, AppSetting.key == key)
    )
    if row is None:
        row = AppSetting(user_id=uid, key=key, value=dict(value))
        db.add(row)
    else:
        row.value = dict(value)
    if commit:
        db.commit()
    return row


def delete_user_setting(
    db: Session,
    key: str,
    *,
    user_id: uuid.UUID | None = None,
    commit: bool = False,
) -> bool:
    """Delete a setting key for the active (or specified) user."""
    uid = _resolve_user_id(db, user_id)
    row = db.scalar(
        select(AppSetting).where(AppSetting.user_id == uid, AppSetting.key == key)
    )
    if row is None:
        return False
    db.delete(row)
    if commit:
        db.commit()
    return True
