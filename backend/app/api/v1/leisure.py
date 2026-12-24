import uuid
from datetime import UTC, datetime
from typing import Any, Literal

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import case, func, select
from sqlalchemy.orm import Session, joinedload

from app.core.database import get_db
from app.models.area import Area
from app.models.goal import Goal
from app.models.leisure import LeisureCategory, LeisureEnergy, LeisureItem, LeisureStatus
from app.services.user_settings import set_user_setting
from app.models.task import Task
from app.schemas.leisure import (
    LeisureCountsOut,
    LeisureItemCreate,
    LeisureItemOut,
    LeisureItemUpdate,
    LeisureProfileOut,
    LeisureProfileUpdate,
    LeisurePromoteTaskOut,
    LeisurePromoteTaskRequest,
    PodcastShowSummaryOut,
    normalize_tag,
)
from app.services.ai_context import LEISURE_PROFILE_KEY, load_leisure_profile
from app.services.task_completion import load_task_out

router = APIRouter(prefix="/leisure", tags=["leisure"])

_ACTIVE_STATUSES = (
    LeisureStatus.TO_CONSUME.value,
    LeisureStatus.IN_PROGRESS.value,
    LeisureStatus.PAUSED.value,
)


def _ensure_utc(dt: datetime | None) -> datetime | None:
    if dt is None:
        return None
    if dt.tzinfo is None:
        return dt.replace(tzinfo=UTC)
    return dt.astimezone(UTC)


def _item_activity_at(item: LeisureItem) -> datetime | None:
    meta = item.external_metadata
    if isinstance(meta, dict):
        raw_played = meta.get("last_played_at")
        if isinstance(raw_played, str) and raw_played.strip():
            try:
                parsed = datetime.fromisoformat(raw_played.replace("Z", "+00:00"))
                return _ensure_utc(parsed)
            except ValueError:
                pass
    return (
        _ensure_utc(item.completed_at)
        or _ensure_utc(item.started_at)
        or _ensure_utc(item.updated_at)
        or _ensure_utc(item.created_at)
    )


def _to_leisure_out(item: LeisureItem) -> LeisureItemOut:
    return LeisureItemOut(
        id=item.id,
        title=item.title,
        category=item.category,
        status=item.status,
        creator=item.creator,
        show_title=item.show_title,
        source=item.source,
        external_id=item.external_id,
        external_metadata=item.external_metadata,
        url=item.url,
        energy_level=item.energy_level,
        estimated_minutes=item.estimated_minutes,
        progress_note=item.progress_note,
        rating=item.rating,
        notes=item.notes,
        tags=list(item.tags or []),
        area_id=item.area_id,
        area_name=item.area.name if item.area else None,
        goal_id=item.goal_id,
        goal_title=item.goal.title if item.goal else None,
        linked_task_id=item.linked_task_id,
        linked_task_title=item.linked_task.title if item.linked_task else None,
        started_at=item.started_at,
        completed_at=item.completed_at,
        created_at=item.created_at,
        updated_at=item.updated_at,
    )


def _load_leisure_out(db: Session, item_id: uuid.UUID) -> LeisureItemOut:
    loaded = db.scalar(
        select(LeisureItem)
        .options(
            joinedload(LeisureItem.area),
            joinedload(LeisureItem.goal),
            joinedload(LeisureItem.linked_task),
        )
        .where(LeisureItem.id == item_id)
    )
    if loaded is None:
        raise HTTPException(status_code=404, detail="Leisure item not found")
    return _to_leisure_out(loaded)


@router.get("/items", response_model=list[LeisureItemOut])
def list_leisure_items(
    view: Literal["active", "suggested", "history", "all"] = Query(default="all"),
    status_filter: LeisureStatus | None = Query(default=None, alias="status"),
    category: LeisureCategory | None = Query(default=None),
    energy_level: LeisureEnergy | None = Query(default=None),
    max_minutes: int | None = Query(default=None, ge=1, le=10000),
    area_id: uuid.UUID | None = Query(default=None),
    tag: str | None = Query(default=None),
    show_title: str | None = Query(default=None),
    source: str | None = Query(default=None),
    q: str | None = Query(default=None),
    db: Session = Depends(get_db),
) -> list[LeisureItemOut]:
    """List leisure items with filters for view, status, category, show_title, source, and q."""
    stmt = select(LeisureItem).options(
        joinedload(LeisureItem.area),
        joinedload(LeisureItem.goal),
        joinedload(LeisureItem.linked_task),
    )

    if view == "active":
        stmt = stmt.where(LeisureItem.status.in_(_ACTIVE_STATUSES))
    elif view == "suggested":
        stmt = stmt.where(LeisureItem.status == LeisureStatus.SUGGESTED.value)
    elif view == "history":
        stmt = stmt.where(
            LeisureItem.status.in_([LeisureStatus.COMPLETED.value, LeisureStatus.DROPPED.value])
        )

    if status_filter is not None:
        stmt = stmt.where(LeisureItem.status == status_filter.value)
    if category is not None:
        stmt = stmt.where(LeisureItem.category == category.value)
    if energy_level is not None:
        stmt = stmt.where(LeisureItem.energy_level == energy_level.value)
    if max_minutes is not None:
        stmt = stmt.where(
            LeisureItem.estimated_minutes.is_not(None),
            LeisureItem.estimated_minutes <= max_minutes,
        )
    if area_id is not None:
        stmt = stmt.where(LeisureItem.area_id == area_id)
    if source is not None and source.strip():
        stmt = stmt.where(LeisureItem.source == source.strip().lower())

    is_history_order = view == "history" or status_filter in (
        LeisureStatus.COMPLETED,
        LeisureStatus.DROPPED,
    )
    if is_history_order:
        stmt = stmt.order_by(
            LeisureItem.completed_at.desc().nulls_last(),
            LeisureItem.updated_at.desc(),
            LeisureItem.created_at.desc(),
        )
    else:
        status_rank = case(
            (LeisureItem.status == LeisureStatus.IN_PROGRESS.value, 0),
            (LeisureItem.status == LeisureStatus.PAUSED.value, 1),
            (LeisureItem.status == LeisureStatus.TO_CONSUME.value, 2),
            (LeisureItem.status == LeisureStatus.COMPLETED.value, 3),
            else_=4,
        )
        stmt = stmt.order_by(
            status_rank.asc(),
            LeisureItem.updated_at.desc(),
            LeisureItem.created_at.desc(),
        )

    items = db.scalars(stmt).all()

    norm_tag = normalize_tag(tag) if tag and tag.strip() else None
    norm_show = " ".join(show_title.split()).lower() if show_title and show_title.strip() else None
    q_norm = q.strip().lower() if q and q.strip() else None

    if norm_tag or norm_show or q_norm:
        filtered: list[LeisureItem] = []
        for item in items:
            item_tags = [str(t).lower() for t in (item.tags or [])]
            if norm_tag and norm_tag not in item_tags:
                continue
            if norm_show:
                item_show = (item.show_title or "").strip() or (item.creator or "").strip()
                if " ".join(item_show.split()).lower() != norm_show:
                    continue
            if q_norm:
                haystack_hit = (
                    q_norm in item.title.lower()
                    or q_norm in (item.show_title or "").lower()
                    or q_norm in (item.creator or "").lower()
                    or q_norm in (item.notes or "").lower()
                    or any(q_norm in t for t in item_tags)
                )
                if not haystack_hit:
                    continue
            filtered.append(item)
        items = filtered

    return [_to_leisure_out(item) for item in items]


@router.get("/podcast-shows", response_model=list[PodcastShowSummaryOut])
def list_podcast_shows(
    view: Literal["active", "history", "all"] = Query(default="all"),
    db: Session = Depends(get_db),
) -> list[PodcastShowSummaryOut]:
    """Aggregate podcast episodes grouped by normalized show_title (fallback creator)."""
    stmt = select(LeisureItem).where(LeisureItem.category == LeisureCategory.PODCAST.value)

    if view == "active":
        stmt = stmt.where(LeisureItem.status.in_(_ACTIVE_STATUSES))
    elif view == "history":
        stmt = stmt.where(
            LeisureItem.status.in_([LeisureStatus.COMPLETED.value, LeisureStatus.DROPPED.value])
        )
    else:
        stmt = stmt.where(
            LeisureItem.status.not_in(
                [LeisureStatus.SUGGESTED.value, LeisureStatus.REJECTED.value]
            )
        )

    items = db.scalars(stmt).all()
    buckets: dict[str, dict[str, Any]] = {}

    for item in items:
        raw_show = (item.show_title or "").strip() or (item.creator or "").strip()
        if not raw_show:
            continue
        norm_key = " ".join(raw_show.split()).lower()
        activity_at = _item_activity_at(item)

        bucket = buckets.get(norm_key)
        if bucket is None:
            bucket = {
                "show_title": raw_show,
                "from_show_title": bool((item.show_title or "").strip()),
                "creator": (item.creator or "").strip() or None,
                "in_progress_count": 0,
                "completed_count": 0,
                "to_consume_count": 0,
                "total_count": 0,
                "last_activity_at": activity_at,
                "sources": set(),
            }
            buckets[norm_key] = bucket
        else:
            if not bucket["from_show_title"] and (item.show_title or "").strip():
                bucket["show_title"] = (item.show_title or "").strip()
                bucket["from_show_title"] = True
            if bucket["creator"] is None and (item.creator or "").strip():
                bucket["creator"] = (item.creator or "").strip()
            if activity_at is not None and (
                bucket["last_activity_at"] is None or activity_at > bucket["last_activity_at"]
            ):
                bucket["last_activity_at"] = activity_at

        bucket["total_count"] += 1
        if item.status == LeisureStatus.IN_PROGRESS.value:
            bucket["in_progress_count"] += 1
        elif item.status == LeisureStatus.COMPLETED.value:
            bucket["completed_count"] += 1
        elif item.status == LeisureStatus.TO_CONSUME.value:
            bucket["to_consume_count"] += 1
        if item.source:
            bucket["sources"].add(item.source)

    sorted_buckets = sorted(
        buckets.values(),
        key=lambda b: (
            b["last_activity_at"] is not None,
            b["last_activity_at"] or datetime.min.replace(tzinfo=UTC),
        ),
        reverse=True,
    )

    return [
        PodcastShowSummaryOut(
            show_title=b["show_title"],
            creator=b["creator"],
            in_progress_count=b["in_progress_count"],
            completed_count=b["completed_count"],
            to_consume_count=b["to_consume_count"],
            total_count=b["total_count"],
            last_activity_at=b["last_activity_at"],
            sources=sorted(b["sources"]),
        )
        for b in sorted_buckets
    ]


@router.get("/counts", response_model=LeisureCountsOut)
def get_leisure_counts(db: Session = Depends(get_db)) -> LeisureCountsOut:
    """Return status and category counts for leisure items."""
    status_rows = db.execute(
        select(LeisureItem.status, func.count(LeisureItem.id)).group_by(LeisureItem.status)
    ).all()
    status_map = dict(status_rows)

    suggested = status_map.get(LeisureStatus.SUGGESTED.value, 0)
    to_consume = status_map.get(LeisureStatus.TO_CONSUME.value, 0)
    in_progress = status_map.get(LeisureStatus.IN_PROGRESS.value, 0)
    paused = status_map.get(LeisureStatus.PAUSED.value, 0)
    completed = status_map.get(LeisureStatus.COMPLETED.value, 0)
    dropped = status_map.get(LeisureStatus.DROPPED.value, 0)

    active_cat_rows = db.execute(
        select(LeisureItem.category, func.count(LeisureItem.id))
        .where(LeisureItem.status.in_(_ACTIVE_STATUSES))
        .group_by(LeisureItem.category)
    ).all()
    active_cat_map = dict(active_cat_rows)

    completed_cat_rows = db.execute(
        select(LeisureItem.category, func.count(LeisureItem.id))
        .where(LeisureItem.status == LeisureStatus.COMPLETED.value)
        .group_by(LeisureItem.category)
    ).all()
    completed_cat_map = dict(completed_cat_rows)

    by_category = {cat.value: active_cat_map.get(cat.value, 0) for cat in LeisureCategory}
    completed_by_category = {
        cat.value: completed_cat_map.get(cat.value, 0) for cat in LeisureCategory
    }

    return LeisureCountsOut(
        suggested=suggested,
        to_consume=to_consume,
        in_progress=in_progress,
        paused=paused,
        completed=completed,
        dropped=dropped,
        active_total=to_consume + in_progress + paused,
        history_total=completed + dropped,
        by_category=by_category,
        completed_by_category=completed_by_category,
    )


@router.post("/items", response_model=LeisureItemOut, status_code=status.HTTP_201_CREATED)
def create_leisure_item(
    payload: LeisureItemCreate, db: Session = Depends(get_db)
) -> LeisureItemOut:
    """Create a new leisure library item."""
    if payload.area_id is not None and db.get(Area, payload.area_id) is None:
        raise HTTPException(status_code=404, detail="Area not found")
    if payload.goal_id is not None and db.get(Goal, payload.goal_id) is None:
        raise HTTPException(status_code=404, detail="Goal not found")

    now = datetime.now(UTC)
    started_at = now if payload.status == LeisureStatus.IN_PROGRESS else None
    completed_at = (
        now if payload.status in (LeisureStatus.COMPLETED, LeisureStatus.DROPPED) else None
    )

    item = LeisureItem(
        title=payload.title,
        category=payload.category.value,
        status=payload.status.value,
        creator=payload.creator,
        show_title=payload.show_title,
        url=payload.url,
        energy_level=payload.energy_level,
        estimated_minutes=payload.estimated_minutes,
        progress_note=payload.progress_note,
        rating=payload.rating,
        notes=payload.notes,
        tags=payload.tags,
        area_id=payload.area_id,
        goal_id=payload.goal_id,
        started_at=started_at,
        completed_at=completed_at,
    )
    db.add(item)
    db.commit()
    return _load_leisure_out(db, item.id)


@router.get("/items/{item_id}", response_model=LeisureItemOut)
def get_leisure_item(item_id: uuid.UUID, db: Session = Depends(get_db)) -> LeisureItemOut:
    """Get a single leisure item by ID."""
    return _load_leisure_out(db, item_id)


@router.patch("/items/{item_id}", response_model=LeisureItemOut)
def update_leisure_item(
    item_id: uuid.UUID, payload: LeisureItemUpdate, db: Session = Depends(get_db)
) -> LeisureItemOut:
    """Partially update a leisure item with field clearing and status transitions."""
    item = db.get(LeisureItem, item_id)
    if item is None:
        raise HTTPException(status_code=404, detail="Leisure item not found")

    fields_set = payload.model_fields_set

    if "title" in fields_set:
        if payload.title is None:
            raise HTTPException(status_code=422, detail="Title cannot be null")
        item.title = payload.title

    if "category" in fields_set:
        if payload.category is None:
            raise HTTPException(status_code=422, detail="Category cannot be null")
        item.category = payload.category.value

    if "area_id" in fields_set:
        if payload.area_id is not None and db.get(Area, payload.area_id) is None:
            raise HTTPException(status_code=404, detail="Area not found")
        item.area_id = payload.area_id

    if "goal_id" in fields_set:
        if payload.goal_id is not None and db.get(Goal, payload.goal_id) is None:
            raise HTTPException(status_code=404, detail="Goal not found")
        item.goal_id = payload.goal_id

    if "creator" in fields_set:
        item.creator = payload.creator
    if "show_title" in fields_set:
        item.show_title = payload.show_title
    if "url" in fields_set:
        item.url = payload.url
    if "energy_level" in fields_set:
        item.energy_level = payload.energy_level
    if "estimated_minutes" in fields_set:
        item.estimated_minutes = payload.estimated_minutes
    if "progress_note" in fields_set:
        item.progress_note = payload.progress_note
    if "rating" in fields_set:
        item.rating = payload.rating
    if "notes" in fields_set:
        item.notes = payload.notes
    if "tags" in fields_set:
        item.tags = payload.tags if payload.tags is not None else []

    if "status" in fields_set:
        if payload.status is None:
            raise HTTPException(status_code=422, detail="Status cannot be null")
        new_status = payload.status.value
        prev_status = item.status
        if new_status != prev_status:
            now = datetime.now(UTC)
            item.status = new_status
            if new_status == LeisureStatus.IN_PROGRESS.value:
                if item.started_at is None:
                    item.started_at = now
                item.completed_at = None
            elif new_status == LeisureStatus.PAUSED.value:
                item.completed_at = None
            elif new_status in (
                LeisureStatus.COMPLETED.value,
                LeisureStatus.DROPPED.value,
            ):
                item.completed_at = now
            elif new_status in (
                LeisureStatus.TO_CONSUME.value,
                LeisureStatus.SUGGESTED.value,
                LeisureStatus.REJECTED.value,
            ):
                item.started_at = None
                item.completed_at = None

    db.commit()
    return _load_leisure_out(db, item.id)


@router.post("/items/{item_id}/approve", response_model=LeisureItemOut)
def approve_leisure_item(item_id: uuid.UUID, db: Session = Depends(get_db)) -> LeisureItemOut:
    """Approve a suggested (or previously rejected) leisure item into the to_consume backlog."""
    item = db.get(LeisureItem, item_id)
    if item is None:
        raise HTTPException(status_code=404, detail="Leisure item not found")
    if item.status not in (LeisureStatus.SUGGESTED.value, LeisureStatus.REJECTED.value):
        raise HTTPException(
            status_code=409,
            detail="Only suggested or rejected items can be approved via this endpoint",
        )
    item.status = LeisureStatus.TO_CONSUME.value
    item.started_at = None
    item.completed_at = None
    db.commit()
    return _load_leisure_out(db, item.id)


@router.post("/items/{item_id}/reject", response_model=LeisureItemOut)
def reject_leisure_item(item_id: uuid.UUID, db: Session = Depends(get_db)) -> LeisureItemOut:
    """Reject/dismiss a suggested leisure item so AI avoids recommending it again."""
    item = db.get(LeisureItem, item_id)
    if item is None:
        raise HTTPException(status_code=404, detail="Leisure item not found")
    if item.status != LeisureStatus.SUGGESTED.value:
        raise HTTPException(
            status_code=409,
            detail="Only suggested items can be rejected via this endpoint",
        )
    item.status = LeisureStatus.REJECTED.value
    item.started_at = None
    item.completed_at = None
    db.commit()
    return _load_leisure_out(db, item.id)


@router.delete("/items/{item_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_leisure_item(item_id: uuid.UUID, db: Session = Depends(get_db)) -> None:
    """Delete a leisure item."""
    item = db.get(LeisureItem, item_id)
    if item is None:
        raise HTTPException(status_code=404, detail="Leisure item not found")
    db.delete(item)
    db.commit()


@router.post(
    "/items/{item_id}/promote-task",
    response_model=LeisurePromoteTaskOut,
    status_code=status.HTTP_201_CREATED,
)
def promote_leisure_item_to_task(
    item_id: uuid.UUID,
    payload: LeisurePromoteTaskRequest | None = None,
    db: Session = Depends(get_db),
) -> LeisurePromoteTaskOut:
    """Create a GTD Task linked to a leisure item and return both item and task."""
    item = db.get(LeisureItem, item_id)
    if item is None:
        raise HTTPException(status_code=404, detail="Leisure item not found")

    req = payload or LeisurePromoteTaskRequest()
    task_title = req.title or item.title
    desc_parts = [part for part in (item.notes, item.url) if part]
    description = "\n\n".join(desc_parts) if desc_parts else None

    task = Task(
        title=task_title,
        description=description,
        status=req.status,
        estimated_minutes=item.estimated_minutes,
        area_id=item.area_id,
        goal_id=item.goal_id,
    )
    db.add(task)
    db.flush()
    item.linked_task_id = task.id
    db.commit()

    return LeisurePromoteTaskOut(
        item=_load_leisure_out(db, item.id),
        task=load_task_out(db, task),
    )


@router.get("/profile", response_model=LeisureProfileOut)
def get_leisure_profile(db: Session = Depends(get_db)) -> LeisureProfileOut:
    """Return the user's leisure taste profile."""
    return load_leisure_profile(db)


@router.put("/profile", response_model=LeisureProfileOut)
def update_leisure_profile(
    payload: LeisureProfileUpdate, db: Session = Depends(get_db)
) -> LeisureProfileOut:
    """Save the user's leisure taste profile."""
    new_val = {
        "bio_preferences": payload.bio_preferences,
        "favorite_tags": payload.favorite_tags,
        "avoid_tags": payload.avoid_tags,
    }
    set_user_setting(db, LEISURE_PROFILE_KEY, new_val, commit=True)
    return load_leisure_profile(db)
