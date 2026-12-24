import email.parser
import email.policy
import json
import math
import uuid
from datetime import UTC, datetime
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from app.core.database import get_db
from app.models.location import LocationVisit
from app.models.place import Place
from app.models.task import Task, TaskStatus
from app.schemas.location import (
    CheckinIn,
    CheckinOut,
    LastPositionOut,
    LocationSearchResponse,
    LocationSettingsOut,
    LocationSettingsUpdate,
    LocationVisitOut,
    PendingVisitGroupOut,
    PendingVisitItemOut,
    PendingVisitsOut,
    TimelineImportOut,
    VisitResolveIn,
    VisitResolveOut,
    WebhookTokenRotateOut,
)
from app.schemas.place import derive_monogram
from app.services.geocoding import GeocodingError, get_active_places_provider, search_places
from app.services.location_matcher import ingest_ping, match_visit_segments
from app.services.location_settings import (
    get_location_settings,
    get_masked_webhook_token,
    get_tracking_state,
    rotate_webhook_token,
    update_location_settings,
    verify_webhook_request,
)
from app.services.task_completion import (
    DEFAULT_LOCATION_COLOR,
    load_task_out,
    mark_task_done,
    resolve_task_location,
)
from app.services.timeline_parser import parse_google_timeline_json

router = APIRouter(prefix="/locations", tags=["locations"])
public_router = APIRouter(prefix="/locations", tags=["locations"])

MAX_TIMELINE_BYTES = 25 * 1024 * 1024
_CLOSED_STATUSES = (TaskStatus.DONE.value, TaskStatus.ARCHIVED.value)


def _ensure_utc(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        return dt.replace(tzinfo=UTC)
    return dt.astimezone(UTC)


def _build_webhook_url(request: Request) -> str:
    try:
        return str(request.url_for("owntracks_webhook"))
    except Exception:
        return f"{str(request.base_url).rstrip('/')}/api/v1/locations/webhook/owntracks"


def _build_settings_out(db: Session, request: Request) -> LocationSettingsOut:
    cfg = get_location_settings(db)
    webhook_configured, webhook_token_masked = get_masked_webhook_token(db)
    state = get_tracking_state(db)
    raw_last = state.get("last_position")
    last_position = LastPositionOut.model_validate(raw_last) if raw_last else None

    return LocationSettingsOut(
        enabled=cfg["enabled"],
        webhook_configured=webhook_configured,
        webhook_url=_build_webhook_url(request),
        webhook_token_masked=webhook_token_masked,
        min_dwell_seconds=cfg["min_dwell_seconds"],
        default_radius_meters=cfg["default_radius_meters"],
        revisit_cooldown_minutes=cfg["revisit_cooldown_minutes"],
        places_provider=get_active_places_provider(),
        last_position=last_position,
    )


def _parse_finite_float(raw: Any, *, field_name: str) -> float:
    if isinstance(raw, bool) or not isinstance(raw, (int, float)):
        raise HTTPException(status_code=422, detail=f"Invalid {field_name}")
    val = float(raw)
    if not math.isfinite(val):
        raise HTTPException(status_code=422, detail=f"Invalid {field_name}")
    return val


def _parse_optional_finite_float(raw: Any) -> float | None:
    if raw is None or isinstance(raw, bool) or not isinstance(raw, (int, float)):
        return None
    val = float(raw)
    return val if math.isfinite(val) else None


def _extract_timeline_bytes(content_type: str, raw_body: bytes) -> bytes:
    if content_type.lower().startswith("multipart/form-data"):
        header_bytes = f"Content-Type: {content_type}\r\nMIME-Version: 1.0\r\n\r\n".encode(
            "latin-1"
        )
        msg = email.parser.BytesParser(policy=email.policy.default).parsebytes(
            header_bytes + raw_body
        )
        if not msg.is_multipart():
            raise HTTPException(status_code=400, detail="Payload multipart non valido")
        fallback_payload: bytes | None = None
        for part in msg.iter_parts():
            field_name = part.get_param("name", header="content-disposition")
            part_bytes = part.get_payload(decode=True)
            if not part_bytes:
                continue
            if field_name == "file":
                return part_bytes
            if fallback_payload is None:
                fallback_payload = part_bytes
        if fallback_payload is None:
            raise HTTPException(
                status_code=400, detail="Nessun file Timeline trovato nella richiesta"
            )
        return fallback_payload
    return raw_body


@router.get("/search", response_model=LocationSearchResponse)
async def search_locations(
    q: str = Query(..., min_length=1, max_length=200),
    lat: float | None = Query(default=None, ge=-90, le=90),
    lng: float | None = Query(default=None, ge=-180, le=180),
    limit: int = Query(default=6, ge=1, le=20),
) -> LocationSearchResponse:
    """Search addresses and POIs via Google Places API (New) or Photon OSM fallback."""
    if not q.strip():
        raise HTTPException(status_code=422, detail="Search query cannot be blank")
    if (lat is None) != (lng is None):
        raise HTTPException(status_code=422, detail="lat and lng must be provided together")
    if (lat is not None and not math.isfinite(lat)) or (
        lng is not None and not math.isfinite(lng)
    ):
        raise HTTPException(status_code=422, detail="Coordinates must be finite numbers")

    try:
        provider, results = await search_places(q, lat=lat, lng=lng, limit=limit)
    except GeocodingError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc

    return LocationSearchResponse(provider=provider, results=results)


@public_router.post("/webhook/owntracks", name="owntracks_webhook")
async def owntracks_webhook(request: Request, db: Session = Depends(get_db)) -> list[Any]:
    """Receive OwnTracks HTTP webhook pings without storing GPS history."""
    ok, reason = verify_webhook_request(db, request)
    if not ok:
        if reason in ("disabled", "unconfigured"):
            raise HTTPException(
                status_code=503,
                detail="Location webhook is disabled or not configured",
            )
        raise HTTPException(status_code=401, detail="Invalid or missing webhook token")

    try:
        payload = await request.json()
    except Exception as exc:
        raise HTTPException(status_code=400, detail="Invalid JSON payload") from exc

    if not isinstance(payload, dict):
        raise HTTPException(status_code=400, detail="OwnTracks payload must be a JSON object")

    event_type = str(payload.get("_type") or "").strip().lower()
    if event_type not in ("location", "transition"):
        return []

    latitude = _parse_finite_float(payload.get("lat"), field_name="lat")
    longitude = _parse_finite_float(payload.get("lon"), field_name="lon")
    if not (-90.0 <= latitude <= 90.0 and -180.0 <= longitude <= 180.0):
        raise HTTPException(status_code=422, detail="Coordinates out of bounds")

    raw_tst = payload.get("tst")
    if raw_tst is not None:
        tst_val = _parse_finite_float(raw_tst, field_name="tst")
        try:
            timestamp = datetime.fromtimestamp(tst_val, tz=UTC)
        except (OSError, OverflowError, ValueError) as exc:
            raise HTTPException(status_code=422, detail="Invalid tst timestamp") from exc
    else:
        timestamp = datetime.now(UTC)

    accuracy_meters = _parse_optional_finite_float(payload.get("acc"))
    velocity_kmh = _parse_optional_finite_float(payload.get("vel"))
    raw_event = payload.get("event")
    transition_event = (
        str(raw_event).strip().lower()
        if event_type == "transition" and isinstance(raw_event, str) and raw_event.strip()
        else None
    )

    ingest_ping(
        db,
        latitude=latitude,
        longitude=longitude,
        timestamp=timestamp,
        source="owntracks",
        accuracy_meters=accuracy_meters,
        velocity_kmh=velocity_kmh,
        event_type=event_type,
        transition_event=transition_event,
    )
    return []


@router.get("/settings", response_model=LocationSettingsOut)
def get_locations_settings_endpoint(
    request: Request, db: Session = Depends(get_db)
) -> LocationSettingsOut:
    """Return location tracking settings, webhook configuration status, and last position."""
    return _build_settings_out(db, request)


@router.put("/settings", response_model=LocationSettingsOut)
def update_locations_settings_endpoint(
    payload: LocationSettingsUpdate,
    request: Request,
    db: Session = Depends(get_db),
) -> LocationSettingsOut:
    """Update location tracking thresholds and enabled flag."""
    update_location_settings(
        db,
        enabled=payload.enabled,
        min_dwell_seconds=payload.min_dwell_seconds,
        default_radius_meters=payload.default_radius_meters,
        revisit_cooldown_minutes=payload.revisit_cooldown_minutes,
    )
    return _build_settings_out(db, request)


@router.post("/settings/rotate-token", response_model=WebhookTokenRotateOut)
def rotate_locations_webhook_token(
    request: Request, db: Session = Depends(get_db)
) -> WebhookTokenRotateOut:
    """Generate and persist a new encrypted webhook token, returning plaintext once."""
    token, _ = rotate_webhook_token(db)
    return WebhookTokenRotateOut(
        webhook_token=token,
        webhook_url=_build_webhook_url(request),
        settings=_build_settings_out(db, request),
    )


def _group_pending_visits(open_visits: list[LocationVisit]) -> list[PendingVisitGroupOut]:
    grouped: dict[str, dict[str, Any]] = {}
    for visit in open_visits:
        task = visit.task
        if visit.place_id is not None:
            group_key = f"place:{visit.place_id}"
        else:
            group_key = (
                f"adhoc:{visit.location_label.strip().lower()}:"
                f"{round(visit.latitude, 4)}:{round(visit.longitude, 4)}"
            )

        resolved_loc = resolve_task_location(task) if task is not None else None
        monogram = (
            resolved_loc.monogram
            if resolved_loc is not None
            else (
                visit.place.monogram
                if visit.place is not None
                else derive_monogram(visit.location_label)
            )
        )
        color = (
            resolved_loc.color
            if resolved_loc is not None
            else (
                (visit.place.color or (visit.place.area.color if visit.place.area else None))
                if visit.place is not None
                else None
            )
            or DEFAULT_LOCATION_COLOR
        )

        arrived = _ensure_utc(visit.arrived_at)
        departed = _ensure_utc(visit.departed_at) if visit.departed_at is not None else None
        activity_ts = departed or arrived
        created_ts = _ensure_utc(visit.created_at)

        item = PendingVisitItemOut(
            visit_id=visit.id,
            task_id=task.id,
            task_title=task.title,
            task_status=task.status,
            task_priority=task.priority,
            task_due_date=task.due_date,
            area_id=task.area_id,
            area_name=task.area.name if task.area else None,
            project_id=task.project_id,
            project_name=task.project.name if task.project else None,
            goal_id=task.goal_id,
            goal_title=task.goal.title if task.goal else None,
            arrived_at=arrived,
            departed_at=departed,
            dwell_seconds=visit.dwell_seconds,
            min_distance_meters=visit.min_distance_meters,
            source=visit.source,
        )

        bucket = grouped.get(group_key)
        if bucket is None:
            grouped[group_key] = {
                "group_key": group_key,
                "place_id": visit.place_id,
                "location_label": visit.location_label,
                "monogram": monogram,
                "color": color,
                "latitude": visit.latitude,
                "longitude": visit.longitude,
                "source": visit.source,
                "arrived_at": arrived,
                "departed_at": departed,
                "dwell_seconds": visit.dwell_seconds,
                "latest_activity": activity_ts,
                "latest_created": created_ts,
                "visits": [item],
            }
        else:
            bucket["visits"].append(item)
            bucket["arrived_at"] = min(bucket["arrived_at"], arrived)
            if departed is not None and (
                bucket["departed_at"] is None or departed > bucket["departed_at"]
            ):
                bucket["departed_at"] = departed
            bucket["dwell_seconds"] = max(bucket["dwell_seconds"], visit.dwell_seconds)
            if activity_ts >= bucket["latest_activity"]:
                bucket["latest_activity"] = activity_ts
                bucket["source"] = visit.source
            if created_ts > bucket["latest_created"]:
                bucket["latest_created"] = created_ts

    sorted_buckets = sorted(
        grouped.values(),
        key=lambda b: (b["latest_activity"], b["latest_created"]),
        reverse=True,
    )

    groups_out: list[PendingVisitGroupOut] = []
    for bucket in sorted_buckets:
        sorted_items = sorted(
            bucket["visits"],
            key=lambda it: (
                -(it.departed_at or it.arrived_at).timestamp(),
                it.task_priority,
                it.task_title.lower(),
            ),
        )
        groups_out.append(
            PendingVisitGroupOut(
                group_key=bucket["group_key"],
                place_id=bucket["place_id"],
                location_label=bucket["location_label"],
                monogram=bucket["monogram"],
                color=bucket["color"],
                latitude=bucket["latitude"],
                longitude=bucket["longitude"],
                source=bucket["source"],
                arrived_at=bucket["arrived_at"],
                departed_at=bucket["departed_at"],
                dwell_seconds=bucket["dwell_seconds"],
                visits=sorted_items,
            )
        )
    return groups_out


@router.get("/visits/pending", response_model=PendingVisitsOut)
def list_pending_visits(db: Session = Depends(get_db)) -> PendingVisitsOut:
    """Return open pending visits grouped by place/location and sorted newest first."""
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

    now = datetime.now(UTC)
    auto_dismissed = False
    open_visits: list[LocationVisit] = []

    for visit in visits:
        task = visit.task
        if task is None or task.status in _CLOSED_STATUSES:
            visit.status = "dismissed"
            visit.resolved_at = now
            auto_dismissed = True
        else:
            open_visits.append(visit)

    if auto_dismissed:
        db.commit()

    return PendingVisitsOut(
        groups=_group_pending_visits(open_visits),
        total_pending_tasks=len(open_visits),
    )


@router.post("/visits/{visit_id}/resolve", response_model=VisitResolveOut)
def resolve_visit(
    visit_id: uuid.UUID,
    payload: VisitResolveIn,
    db: Session = Depends(get_db),
) -> VisitResolveOut:
    """Resolve a pending visit (complete + optional follow-up, not_yet, or dismiss)."""
    visit = db.get(LocationVisit, visit_id)
    if visit is None:
        raise HTTPException(status_code=404, detail="Visit not found")
    if visit.status != "pending":
        raise HTTPException(status_code=409, detail="Visit already resolved")

    task = db.get(Task, visit.task_id)
    if task is None:
        raise HTTPException(status_code=404, detail="Associated task not found")

    if payload.action != "complete" and payload.followup is not None:
        raise HTTPException(
            status_code=422, detail="Follow-up task can only be created when completing a visit"
        )

    now = datetime.now(UTC)
    completed_task_out = None
    followup_task_out = None
    followup_task: Task | None = None

    if payload.action == "complete":
        mark_task_done(db, task)
        visit.status = "completed"
        visit.resolved_at = now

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
                location_radius_meters=task.location_radius_meters if fu.keep_location else None,
                location_monogram=task.location_monogram if fu.keep_location else None,
            )
            db.add(followup_task)
            db.flush()
            visit.followup_task_id = followup_task.id
    elif payload.action == "not_yet":
        visit.status = "not_yet"
        visit.resolved_at = now
    else:
        visit.status = "dismissed"
        visit.resolved_at = now

    db.commit()
    db.refresh(visit)

    if payload.action == "complete":
        completed_task_out = load_task_out(db, task)
        if followup_task is not None:
            followup_task_out = load_task_out(db, followup_task)

    return VisitResolveOut(
        visit=LocationVisitOut.model_validate(visit),
        completed_task=completed_task_out,
        followup_task=followup_task_out,
    )


@router.post("/import/timeline", response_model=TimelineImportOut)
async def import_google_timeline(
    request: Request,
    days: int = Query(default=7, ge=1, le=30),
    db: Session = Depends(get_db),
) -> TimelineImportOut:
    """Import Google Timeline JSON (on-device semanticSegments or legacy timelineObjects)."""
    content_length = request.headers.get("content-length")
    if content_length:
        try:
            if int(content_length) > MAX_TIMELINE_BYTES:
                raise HTTPException(
                    status_code=413, detail="File troppo grande (massimo 25 MB)"
                )
        except ValueError:
            pass

    chunks: list[bytes] = []
    total_size = 0
    async for chunk in request.stream():
        total_size += len(chunk)
        if total_size > MAX_TIMELINE_BYTES:
            raise HTTPException(status_code=413, detail="File troppo grande (massimo 25 MB)")
        chunks.append(chunk)

    raw_bytes = b"".join(chunks)
    if not raw_bytes:
        raise HTTPException(status_code=400, detail="Corpo della richiesta vuoto")

    content_type = request.headers.get("content-type", "")
    json_bytes = _extract_timeline_bytes(content_type, raw_bytes)

    try:
        payload = json.loads(json_bytes.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise HTTPException(status_code=400, detail="File JSON Timeline non valido") from exc

    try:
        segments_scanned, segments = parse_google_timeline_json(payload, days=days)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    matched = match_visit_segments(db, segments, source="google_timeline")
    return TimelineImportOut(
        segments_scanned=segments_scanned,
        visits_matched=matched["visits_matched"],
        pending_created=matched["pending_created"],
    )


@router.post("/checkin", response_model=CheckinOut)
def browser_checkin(
    payload: CheckinIn,
    db: Session = Depends(get_db),
) -> CheckinOut:
    """Perform an immediate browser location check-in without storing GPS history."""
    result = ingest_ping(
        db,
        latitude=payload.latitude,
        longitude=payload.longitude,
        timestamp=datetime.now(UTC),
        source="browser_checkin",
        accuracy_meters=payload.accuracy_meters,
        event_type="location",
        confirm_immediately=True,
    )
    return CheckinOut(
        last_position=LastPositionOut.model_validate(result["last_position"]),
        matched_count=result["matched_count"],
        pending_visits=[
            LocationVisitOut.model_validate(visit) for visit in result["pending_visits"]
        ],
    )
