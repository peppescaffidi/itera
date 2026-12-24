from __future__ import annotations

import math
from datetime import UTC, datetime
from typing import Any, Literal

from mcp.server.mcpserver.exceptions import ToolError
from pydantic import ValidationError
from sqlalchemy import select, update
from sqlalchemy.orm import joinedload

from app.api.v1.locations import _group_pending_visits
from app.api.v1.places import (
    _ensure_unique_slug,
    _get_open_place_task_counts,
    _load_place_out,
    _to_place_out,
)
from app.mcp.helpers import (
    check_write_access,
    get_db_session,
    parse_uuid,
    require_confirm,
    require_uuid,
    validate_clear_fields,
)
from app.mcp.instance import mcp_server
from app.models.area import Area
from app.models.location import LocationVisit
from app.models.place import Place
from app.models.task import Task, TaskStatus
from app.schemas.location import (
    CheckinOut,
    LastPositionOut,
    LocationVisitOut,
    PendingVisitsOut,
    VisitResolveIn,
    VisitResolveOut,
)
from app.schemas.place import PlaceCreate, PlaceUpdate, derive_monogram, slugify_place_name
from app.services.activity_logger import (
    log_task_completed,
    log_task_created,
    sync_today_daily_note_safe,
)
from app.services.geocoding import GeocodingError, search_places
from app.services.location_matcher import ingest_ping
from app.services.task_completion import load_task_out, mark_task_done

_CLOSED_STATUSES = (TaskStatus.DONE.value, TaskStatus.ARCHIVED.value)
_PLACE_CLEARABLE_FIELDS = {"address", "color", "area_id", "external_place_id"}


@mcp_server.tool()
async def manage_places(
    action: Literal["list", "search", "create", "update", "delete"] = "list",
    place_id: str | None = None,
    include_archived: bool = False,
    q: str | None = None,
    lat: float | None = None,
    lng: float | None = None,
    limit: int = 6,
    name: str | None = None,
    slug: str | None = None,
    address: str | None = None,
    latitude: float | None = None,
    longitude: float | None = None,
    radius_meters: int | None = None,
    monogram: str | None = None,
    color: str | None = None,
    area_id: str | None = None,
    external_place_id: str | None = None,
    is_archived: bool | None = None,
    clear_fields: list[str] | None = None,
    confirm: bool = False,
) -> dict[str, Any] | list[dict[str, Any]]:
    """Manage saved Mission Map places and geocode addresses/POIs.
    - action='list': list saved places with open task counts.
    - action='search': geocode query `q` (optional `lat`, `lng`, `limit`).
    - action='create': create a saved place (requires `name`, `latitude`, `longitude`).
    - action='update': partially update a place (`place_id`, fields, `is_archived`, `clear_fields`).
    - action='delete': permanently delete a place (`place_id`, `confirm=True`; unlinks tasks).
    """
    if action == "search":
        if not q or not q.strip():
            raise ToolError("q is required for action='search'")
        if (lat is None) != (lng is None):
            raise ToolError("lat and lng must be provided together")
        if (lat is not None and (not math.isfinite(lat) or not (-90 <= lat <= 90))) or (
            lng is not None and (not math.isfinite(lng) or not (-180 <= lng <= 180))
        ):
            raise ToolError("lat/lng must be finite valid coordinates")
        clamped = max(1, min(limit, 20))
        try:
            provider, results = await search_places(q, lat=lat, lng=lng, limit=clamped)
        except GeocodingError as exc:
            raise ToolError(f"Geocoding search failed: {exc}") from exc
        return {
            "provider": provider,
            "results": [r.model_dump(mode="json") for r in results],
        }

    if action == "list":
        with get_db_session() as db:
            stmt = select(Place).options(joinedload(Place.area)).order_by(Place.name.asc())
            if not include_archived:
                stmt = stmt.where(Place.is_archived.is_(False))
            places = db.scalars(stmt).all()
            counts = _get_open_place_task_counts(db)
            return [_to_place_out(p, counts.get(p.id, 0)).model_dump(mode="json") for p in places]

    check_write_access()

    if action == "create":
        if name is None or latitude is None or longitude is None:
            raise ToolError("name, latitude, and longitude are required for action='create'")
        try:
            payload = PlaceCreate(
                name=name,
                slug=slug,
                address=address,
                latitude=latitude,
                longitude=longitude,
                radius_meters=radius_meters if radius_meters is not None else 150,
                monogram=monogram,
                color=color,
                area_id=parse_uuid(area_id, "area_id"),
                external_place_id=external_place_id,
            )
        except ValidationError as exc:
            raise ToolError(f"Invalid place data: {exc}") from exc

        with get_db_session() as db:
            if payload.area_id is not None and db.get(Area, payload.area_id) is None:
                raise ToolError(f"Area not found: {area_id}")
            if payload.slug is not None:
                final_slug = slugify_place_name(payload.slug)
                if db.scalar(select(Place.id).where(Place.slug == final_slug)) is not None:
                    raise ToolError(f"Place slug already exists: {final_slug}")
            else:
                final_slug = _ensure_unique_slug(db, slugify_place_name(payload.name))

            final_monogram = payload.monogram or derive_monogram(payload.name)
            place = Place(
                name=payload.name,
                slug=final_slug,
                address=payload.address,
                latitude=payload.latitude,
                longitude=payload.longitude,
                radius_meters=payload.radius_meters,
                monogram=final_monogram,
                color=payload.color,
                area_id=payload.area_id,
                external_place_id=payload.external_place_id,
            )
            db.add(place)
            db.commit()
            return _load_place_out(db, place.id, 0).model_dump(mode="json")

    pid = require_uuid(place_id, "place_id")

    if action == "update":
        to_clear = validate_clear_fields(clear_fields, _PLACE_CLEARABLE_FIELDS)
        raw: dict[str, Any] = {}
        for k, v in (
            ("name", name),
            ("slug", slug),
            ("address", address),
            ("latitude", latitude),
            ("longitude", longitude),
            ("radius_meters", radius_meters),
            ("monogram", monogram),
            ("color", color),
            ("external_place_id", external_place_id),
            ("is_archived", is_archived),
        ):
            if v is not None:
                raw[k] = v
        if area_id is not None:
            raw["area_id"] = parse_uuid(area_id, "area_id")

        try:
            payload = PlaceUpdate(**raw)
        except ValidationError as exc:
            raise ToolError(f"Invalid place update data: {exc}") from exc

        with get_db_session() as db:
            place = db.get(Place, pid)
            if place is None:
                raise ToolError(f"Place not found: {place_id}")

            fields_set = payload.model_fields_set
            if "name" in fields_set and payload.name is not None:
                place.name = payload.name
            if "latitude" in fields_set and payload.latitude is not None:
                place.latitude = payload.latitude
            if "longitude" in fields_set and payload.longitude is not None:
                place.longitude = payload.longitude
            if "radius_meters" in fields_set and payload.radius_meters is not None:
                place.radius_meters = payload.radius_meters

            if "area_id" in to_clear:
                place.area_id = None
            elif "area_id" in fields_set:
                if payload.area_id is not None and db.get(Area, payload.area_id) is None:
                    raise ToolError(f"Area not found: {area_id}")
                place.area_id = payload.area_id

            if "slug" in fields_set and payload.slug is not None:
                final_slug = slugify_place_name(payload.slug)
                existing = db.scalar(
                    select(Place.id).where(Place.slug == final_slug, Place.id != place.id)
                )
                if existing is not None:
                    raise ToolError(f"Place slug already exists: {final_slug}")
                place.slug = final_slug

            if "monogram" in fields_set:
                place.monogram = payload.monogram or derive_monogram(place.name)
            if "address" in to_clear:
                place.address = None
            elif "address" in fields_set:
                place.address = payload.address
            if "color" in to_clear:
                place.color = None
            elif "color" in fields_set:
                place.color = payload.color
            if "external_place_id" in to_clear:
                place.external_place_id = None
            elif "external_place_id" in fields_set:
                place.external_place_id = payload.external_place_id
            if "is_archived" in fields_set and payload.is_archived is not None:
                place.is_archived = payload.is_archived

            db.commit()
            counts = _get_open_place_task_counts(db)
            return _load_place_out(db, place.id, counts.get(place.id, 0)).model_dump(mode="json")

    # action == "delete"
    require_confirm(
        confirm,
        f"delete place {place_id}",
        safe_alternative="manage_places(action='update', place_id=..., is_archived=True)",
    )
    with get_db_session() as db:
        place = db.get(Place, pid)
        if place is None:
            raise ToolError(f"Place not found: {place_id}")
        place_name = place.name
        db.execute(update(Task).where(Task.place_id == pid).values(place_id=None))
        db.execute(update(LocationVisit).where(LocationVisit.place_id == pid).values(place_id=None))
        db.delete(place)
        db.commit()
        return {"deleted": True, "place_id": str(pid), "name": place_name}


@mcp_server.tool()
def manage_location_visits(
    action: Literal["list_pending", "resolve", "checkin"] = "list_pending",
    visit_id: str | None = None,
    resolution: Literal["complete", "not_yet", "dismiss"] | None = None,
    followup: dict[str, Any] | None = None,
    latitude: float | None = None,
    longitude: float | None = None,
    accuracy_meters: float | None = None,
) -> dict[str, Any]:
    """Inspect and resolve Mission Map location visits or trigger a manual check-in.
    - action='list_pending': list open pending visits grouped by place/location.
    - action='resolve': resolve a pending visit (`visit_id`, `resolution`: complete|not_yet|dismiss,
      optional `followup` dict with `title`, `due_date`, `due_time`, `priority`, `status`,
      `keep_location`).
    - action='checkin': check in at (`latitude`, `longitude`, optional `accuracy_meters`).
    """
    if action != "list_pending":
        check_write_access()

    if action == "list_pending":
        with get_db_session() as db:
            visits = db.scalars(
                select(LocationVisit)
                .options(
                    joinedload(LocationVisit.place).joinedload(Place.area),
                    joinedload(LocationVisit.task).joinedload(Task.area),
                    joinedload(LocationVisit.task).joinedload(Task.project),
                    joinedload(LocationVisit.task).joinedload(Task.goal),
                    joinedload(LocationVisit.task).joinedload(Task.place).joinedload(Place.area),
                )
                .where(LocationVisit.status == "pending")
            ).all()
            open_visits = [
                v for v in visits if v.task is not None and v.task.status not in _CLOSED_STATUSES
            ]
            return PendingVisitsOut(
                groups=_group_pending_visits(open_visits),
                total_pending_tasks=len(open_visits),
            ).model_dump(mode="json")

    if action == "checkin":
        if latitude is None or longitude is None:
            raise ToolError("latitude and longitude are required for action='checkin'")
        if not (math.isfinite(latitude) and -90 <= latitude <= 90) or not (
            math.isfinite(longitude) and -180 <= longitude <= 180
        ):
            raise ToolError("latitude/longitude must be valid finite coordinates")
        with get_db_session() as db:
            result = ingest_ping(
                db,
                latitude=latitude,
                longitude=longitude,
                timestamp=datetime.now(UTC),
                source="browser_checkin",
                accuracy_meters=accuracy_meters,
                event_type="location",
                confirm_immediately=True,
            )
            return CheckinOut(
                last_position=LastPositionOut.model_validate(result["last_position"]),
                matched_count=result["matched_count"],
                pending_visits=[
                    LocationVisitOut.model_validate(v) for v in result["pending_visits"]
                ],
            ).model_dump(mode="json")

    # action == "resolve"
    vid = require_uuid(visit_id, "visit_id")
    if resolution is None:
        raise ToolError("resolution ('complete'|'not_yet'|'dismiss') is required")
    try:
        payload = VisitResolveIn(action=resolution, followup=followup)  # type: ignore[arg-type]
    except ValidationError as exc:
        raise ToolError(f"Invalid visit resolution payload: {exc}") from exc

    if payload.action != "complete" and payload.followup is not None:
        raise ToolError("followup task can only be created when resolution='complete'")

    sync_needed = False
    with get_db_session() as db:
        visit = db.get(LocationVisit, vid)
        if visit is None:
            raise ToolError(f"Visit not found: {visit_id}")
        if visit.status != "pending":
            raise ToolError(f"Visit already resolved (status={visit.status})")
        task = db.get(Task, visit.task_id)
        if task is None:
            raise ToolError("Associated task not found")

        now = datetime.now(UTC)
        followup_task: Task | None = None
        if payload.action == "complete":
            mark_task_done(db, task)
            log_task_completed(db, task, source="mcp")
            visit.status = "completed"
            visit.resolved_at = now
            sync_needed = True

            if payload.followup is not None:
                fu = payload.followup
                followup_task = Task(
                    title=fu.title,
                    status=fu.status,
                    priority=fu.priority,
                    due_date=fu.due_date,
                    due_time=fu.due_time,
                    area_id=task.area_id,
                    project_id=task.project_id,
                    goal_id=task.goal_id,
                    place_id=task.place_id if fu.keep_location else None,
                    location_name=task.location_name if fu.keep_location else None,
                    location_address=task.location_address if fu.keep_location else None,
                    location_lat=task.location_lat if fu.keep_location else None,
                    location_lng=task.location_lng if fu.keep_location else None,
                    location_radius_meters=task.location_radius_meters
                    if fu.keep_location
                    else None,
                    location_monogram=task.location_monogram if fu.keep_location else None,
                )
                db.add(followup_task)
                db.flush()
                log_task_created(db, followup_task, source="mcp")
                visit.followup_task_id = followup_task.id
        elif payload.action == "not_yet":
            visit.status = "not_yet"
            visit.resolved_at = now
        else:
            visit.status = "dismissed"
            visit.resolved_at = now

        db.commit()
        db.refresh(visit)
        completed_task_out = load_task_out(db, task) if payload.action == "complete" else None
        followup_task_out = load_task_out(db, followup_task) if followup_task is not None else None
        out = VisitResolveOut(
            visit=LocationVisitOut.model_validate(visit),
            completed_task=completed_task_out,
            followup_task=followup_task_out,
        ).model_dump(mode="json")

    if sync_needed:
        sync_today_daily_note_safe()
    return out
