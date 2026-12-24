import uuid

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func, select, update
from sqlalchemy.orm import Session, joinedload

from app.core.database import get_db
from app.models.area import Area
from app.models.location import LocationVisit
from app.models.place import Place
from app.models.task import Task, TaskStatus
from app.schemas.place import (
    PlaceCreate,
    PlaceOut,
    PlaceUpdate,
    derive_monogram,
    slugify_place_name,
)

router = APIRouter(prefix="/places", tags=["places"])

_CLOSED_STATUSES = (TaskStatus.DONE.value, TaskStatus.ARCHIVED.value)


def _get_open_place_task_counts(db: Session) -> dict[uuid.UUID, int]:
    return dict(
        db.execute(
            select(Task.place_id, func.count(Task.id))
            .where(Task.place_id.is_not(None), Task.status.not_in(_CLOSED_STATUSES))
            .group_by(Task.place_id)
        ).all()
    )


def _ensure_unique_slug(
    db: Session, base_slug: str, *, exclude_id: uuid.UUID | None = None
) -> str:
    candidate = base_slug[:100].strip("-") or "luogo"
    suffix = 2
    while True:
        stmt = select(Place.id).where(Place.slug == candidate)
        if exclude_id is not None:
            stmt = stmt.where(Place.id != exclude_id)
        if db.scalar(stmt) is None:
            return candidate
        tail = f"-{suffix}"
        max_prefix_len = 100 - len(tail)
        candidate = f"{base_slug[:max_prefix_len].rstrip('-') or 'luogo'}{tail}"
        suffix += 1


def _to_place_out(place: Place, open_task_count: int) -> PlaceOut:
    return PlaceOut(
        id=place.id,
        name=place.name,
        slug=place.slug,
        address=place.address,
        latitude=place.latitude,
        longitude=place.longitude,
        radius_meters=place.radius_meters,
        monogram=place.monogram,
        color=place.color,
        area_id=place.area_id,
        area_name=place.area.name if place.area else None,
        external_place_id=place.external_place_id,
        is_archived=place.is_archived,
        open_task_count=open_task_count,
        created_at=place.created_at,
        updated_at=place.updated_at,
    )


def _load_place_out(db: Session, place_id: uuid.UUID, open_task_count: int) -> PlaceOut:
    loaded = db.scalar(select(Place).options(joinedload(Place.area)).where(Place.id == place_id))
    if loaded is None:
        raise HTTPException(status_code=404, detail="Place not found")
    return _to_place_out(loaded, open_task_count)


@router.get("", response_model=list[PlaceOut])
def list_places(
    include_archived: bool = Query(default=False),
    db: Session = Depends(get_db),
) -> list[PlaceOut]:
    """List saved places with open task counts."""
    stmt = select(Place).options(joinedload(Place.area)).order_by(Place.name.asc())
    if not include_archived:
        stmt = stmt.where(Place.is_archived.is_(False))
    places = db.scalars(stmt).all()
    counts = _get_open_place_task_counts(db)
    return [_to_place_out(place, counts.get(place.id, 0)) for place in places]


@router.post("", response_model=PlaceOut, status_code=status.HTTP_201_CREATED)
def create_place(payload: PlaceCreate, db: Session = Depends(get_db)) -> PlaceOut:
    """Create a saved place with unique slug and auto-derived monogram."""
    if payload.area_id is not None and db.get(Area, payload.area_id) is None:
        raise HTTPException(status_code=404, detail="Area not found")

    if payload.slug is not None:
        slug = slugify_place_name(payload.slug)
        if db.scalar(select(Place.id).where(Place.slug == slug)) is not None:
            raise HTTPException(status_code=409, detail="Place slug already exists")
    else:
        slug = _ensure_unique_slug(db, slugify_place_name(payload.name))

    monogram = payload.monogram or derive_monogram(payload.name)

    place = Place(
        name=payload.name,
        slug=slug,
        address=payload.address,
        latitude=payload.latitude,
        longitude=payload.longitude,
        radius_meters=payload.radius_meters,
        monogram=monogram,
        color=payload.color,
        area_id=payload.area_id,
        external_place_id=payload.external_place_id,
    )
    db.add(place)
    db.commit()
    return _load_place_out(db, place.id, 0)


@router.patch("/{place_id}", response_model=PlaceOut)
def update_place(
    place_id: uuid.UUID, payload: PlaceUpdate, db: Session = Depends(get_db)
) -> PlaceOut:
    """Partially update a saved place."""
    place = db.get(Place, place_id)
    if place is None:
        raise HTTPException(status_code=404, detail="Place not found")

    fields_set = payload.model_fields_set

    if "name" in fields_set:
        if payload.name is None:
            raise HTTPException(status_code=422, detail="Place name cannot be null")
        place.name = payload.name

    if "latitude" in fields_set:
        if payload.latitude is None:
            raise HTTPException(status_code=422, detail="latitude cannot be null")
        place.latitude = payload.latitude

    if "longitude" in fields_set:
        if payload.longitude is None:
            raise HTTPException(status_code=422, detail="longitude cannot be null")
        place.longitude = payload.longitude

    if "radius_meters" in fields_set:
        if payload.radius_meters is None:
            raise HTTPException(status_code=422, detail="radius_meters cannot be null")
        place.radius_meters = payload.radius_meters

    if "area_id" in fields_set:
        if payload.area_id is not None and db.get(Area, payload.area_id) is None:
            raise HTTPException(status_code=404, detail="Area not found")
        place.area_id = payload.area_id

    if "slug" in fields_set:
        if payload.slug is not None:
            slug = slugify_place_name(payload.slug)
            existing = db.scalar(
                select(Place.id).where(Place.slug == slug, Place.id != place.id)
            )
            if existing is not None:
                raise HTTPException(status_code=409, detail="Place slug already exists")
            place.slug = slug
        else:
            place.slug = _ensure_unique_slug(
                db, slugify_place_name(place.name), exclude_id=place.id
            )

    if "monogram" in fields_set:
        place.monogram = payload.monogram or derive_monogram(place.name)

    if "address" in fields_set:
        place.address = payload.address
    if "color" in fields_set:
        place.color = payload.color
    if "external_place_id" in fields_set:
        place.external_place_id = payload.external_place_id
    if "is_archived" in fields_set and payload.is_archived is not None:
        place.is_archived = payload.is_archived

    db.commit()
    counts = _get_open_place_task_counts(db)
    return _load_place_out(db, place.id, counts.get(place.id, 0))


@router.delete("/{place_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_place(place_id: uuid.UUID, db: Session = Depends(get_db)) -> None:
    """Delete a saved place, unlinking tasks and visits rather than deleting them."""
    place = db.get(Place, place_id)
    if place is None:
        raise HTTPException(status_code=404, detail="Place not found")

    db.execute(update(Task).where(Task.place_id == place_id).values(place_id=None))
    db.execute(
        update(LocationVisit).where(LocationVisit.place_id == place_id).values(place_id=None)
    )
    db.delete(place)
    db.commit()
