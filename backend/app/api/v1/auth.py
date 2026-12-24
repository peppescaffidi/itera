from __future__ import annotations

from fastapi import APIRouter, Depends

from app.core.auth import get_current_user
from app.models.user import User

router = APIRouter(prefix="/auth", tags=["auth"])


@router.get("/me")
def get_me(user: User = Depends(get_current_user)) -> dict[str, str | None]:
    """Return the authenticated user's profile."""
    return {
        "email": user.email,
        "user_id": str(user.id),
        "display_name": user.display_name,
    }
