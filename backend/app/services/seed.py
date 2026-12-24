from __future__ import annotations

import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.area import Area

DEFAULT_AREAS = [
    {"name": "Home", "slug": "home", "icon": "home", "color": "#10b981", "sort_order": 1},
    {"name": "Lavoro", "slug": "lavoro", "icon": "briefcase", "color": "#3b82f6", "sort_order": 2},
    {"name": "Studio", "slug": "studio", "icon": "book-open", "color": "#8b5cf6", "sort_order": 3},
]


def seed_default_areas(db: Session, user_id: uuid.UUID) -> None:
    """Idempotently create the 3 default GTD areas (Home, Lavoro, Studio) for a user."""
    existing_slugs = set(
        db.scalars(select(Area.slug).where(Area.user_id == user_id)).all()
    )
    created = False
    for area_data in DEFAULT_AREAS:
        if area_data["slug"] not in existing_slugs:
            db.add(Area(user_id=user_id, **area_data))
            created = True
    if created:
        db.commit()
