from __future__ import annotations

from datetime import UTC, datetime
from typing import TYPE_CHECKING

from fastapi import Depends, HTTPException, Request, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.database import get_db, set_rls_user_context
from app.core.extensions import get_auth_provider, get_startup_validator

if TYPE_CHECKING:
    from app.models.user import User

LOCAL_USER_EMAIL = "dev@local"
LOCAL_USER_DISPLAY_NAME = "Local User"


def validate_startup_security() -> None:
    """Delegate startup security validation to the registered extension, if any."""
    validator = get_startup_validator()
    if validator is not None:
        validator()


def upsert_local_user(
    db: Session,
    *,
    email: str = LOCAL_USER_EMAIL,
    display_name: str | None = LOCAL_USER_DISPLAY_NAME,
) -> User:
    """Load or create the local single-user account and seed default areas."""
    from app.models.user import User
    from app.services.seed import seed_default_areas

    normalized_email = email.strip().lower()
    now = datetime.now(UTC)
    user = db.scalar(select(User).where(User.email == normalized_email))
    is_new = False

    if user is None:
        user = User(
            email=normalized_email,
            display_name=display_name,
            is_active=True,
            last_login_at=now,
        )
        db.add(user)
        db.flush()
        is_new = True
    else:
        if not user.is_active:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Access forbidden: user account is inactive",
            )
        if display_name and not user.display_name:
            user.display_name = display_name
        user.last_login_at = now

    db.commit()
    db.refresh(user)

    set_rls_user_context(db, user.id)
    if is_new:
        seed_default_areas(db, user.id)

    return user


def local_single_user_auth(request: Request, db: Session) -> User:
    """Authenticate as the single local user and bind session context."""
    user = upsert_local_user(db)
    request.state.current_user = user
    return user


def get_current_user(
    request: Request,
    db: Session = Depends(get_db),
) -> User:
    """Authenticate request via registered extension provider or local single-user auth."""
    provider = get_auth_provider()
    if provider is not None:
        user = provider(request, db)
        request.state.current_user = user
        return user
    return local_single_user_auth(request, db)


def require_allowed_user(user: User = Depends(get_current_user)) -> str:
    """Verify user authentication and return the verified lowercase email."""
    return user.email
