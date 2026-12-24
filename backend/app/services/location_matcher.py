import math
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy import and_, or_, select
from sqlalchemy.orm import Session, joinedload

from app.models.location import LocationVisit
from app.models.place import Place
from app.models.task import Task, TaskStatus
from app.services.location_settings import (
    get_location_settings,
    get_tracking_state,
    save_tracking_state,
)
from app.services.task_completion import resolve_task_location
from app.services.timeline_parser import VisitSegment

_CLOSED_STATUSES = (TaskStatus.DONE.value, TaskStatus.ARCHIVED.value)
EARTH_RADIUS_METERS = 6_371_000.0
MAX_ACCURACY_METERS = 150.0
MAX_TRANSIT_VELOCITY_KMH = 20.0
STALE_STAY_TIMEOUT = timedelta(minutes=30)


@dataclass
class _TargetGroup:
    target_key: str
    place_id: Any
    label: str
    latitude: float
    longitude: float
    radius_meters: int
    tasks: list[Task] = field(default_factory=list)


def _ensure_utc(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        return dt.replace(tzinfo=UTC)
    return dt.astimezone(UTC)


def haversine_meters(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Calculate great-circle distance in meters between two WGS84 coordinates."""
    phi1 = math.radians(lat1)
    phi2 = math.radians(lat2)
    d_phi = math.radians(lat2 - lat1)
    d_lambda = math.radians(lon2 - lon1)

    a = (
        math.sin(d_phi / 2.0) ** 2
        + math.cos(phi1) * math.cos(phi2) * math.sin(d_lambda / 2.0) ** 2
    )
    a = max(0.0, min(1.0, a))
    c = 2.0 * math.atan2(math.sqrt(a), math.sqrt(1.0 - a))
    return EARTH_RADIUS_METERS * c


def _load_open_target_groups(
    db: Session, *, default_radius_meters: int
) -> dict[str, _TargetGroup]:
    tasks = db.scalars(
        select(Task)
        .options(
            joinedload(Task.area),
            joinedload(Task.place).joinedload(Place.area),
        )
        .where(
            Task.status.not_in(_CLOSED_STATUSES),
            or_(
                Task.place_id.is_not(None),
                and_(Task.location_lat.is_not(None), Task.location_lng.is_not(None)),
            ),
        )
    ).all()

    groups: dict[str, _TargetGroup] = {}
    for task in tasks:
        resolved = resolve_task_location(task, default_radius_meters=default_radius_meters)
        if resolved is None:
            continue

        uses_shared_place = (
            task.place_id is not None
            and task.location_lat is None
            and task.location_lng is None
            and task.location_radius_meters is None
        )
        target_key = f"place:{task.place_id}" if uses_shared_place else f"task:{task.id}"

        group = groups.get(target_key)
        if group is None:
            group = _TargetGroup(
                target_key=target_key,
                place_id=resolved.place_id,
                label=resolved.label,
                latitude=resolved.latitude,
                longitude=resolved.longitude,
                radius_meters=resolved.radius_meters,
            )
            groups[target_key] = group
        group.tasks.append(task)

    return groups


def _record_visit_for_task(
    db: Session,
    *,
    task: Task,
    target: _TargetGroup,
    source: str,
    arrived_at: datetime,
    departed_at: datetime,
    dwell_seconds: int,
    min_distance_meters: float,
    check_ts: datetime,
    revisit_cooldown_minutes: int,
) -> tuple[LocationVisit | None, bool]:
    """Create or deduplicate a pending LocationVisit for one open task, honoring cooldown."""
    arrived_utc = _ensure_utc(arrived_at)
    departed_utc = _ensure_utc(departed_at)
    check_utc = _ensure_utc(check_ts)

    existing_pending = db.scalar(
        select(LocationVisit)
        .where(LocationVisit.task_id == task.id, LocationVisit.status == "pending")
        .order_by(LocationVisit.arrived_at.desc())
    )
    if existing_pending is not None:
        existing_arrived = _ensure_utc(existing_pending.arrived_at)
        existing_departed = _ensure_utc(existing_pending.departed_at or existing_arrived)
        is_continuous = arrived_utc <= existing_departed + STALE_STAY_TIMEOUT
        new_departed = max(existing_departed, departed_utc)
        existing_pending.departed_at = new_departed
        if is_continuous:
            existing_pending.dwell_seconds = max(
                existing_pending.dwell_seconds,
                int((new_departed - existing_arrived).total_seconds()),
                dwell_seconds,
            )
        else:
            existing_pending.dwell_seconds = max(existing_pending.dwell_seconds, dwell_seconds)
        if existing_pending.min_distance_meters is None:
            existing_pending.min_distance_meters = min_distance_meters
        else:
            existing_pending.min_distance_meters = min(
                existing_pending.min_distance_meters, min_distance_meters
            )
        return existing_pending, False

    last_not_yet = db.scalar(
        select(LocationVisit)
        .where(LocationVisit.task_id == task.id, LocationVisit.status == "not_yet")
        .order_by(LocationVisit.resolved_at.desc().nulls_last(), LocationVisit.updated_at.desc())
    )
    if last_not_yet is not None:
        resolved_ref = last_not_yet.resolved_at or last_not_yet.updated_at
        if resolved_ref is not None:
            elapsed = check_utc - _ensure_utc(resolved_ref)
            if elapsed < timedelta(minutes=revisit_cooldown_minutes):
                return None, False

    visit = LocationVisit(
        task_id=task.id,
        place_id=target.place_id,
        location_label=target.label,
        latitude=target.latitude,
        longitude=target.longitude,
        source=source,
        arrived_at=arrived_utc,
        departed_at=departed_utc,
        dwell_seconds=max(0, dwell_seconds),
        min_distance_meters=round(min_distance_meters, 2),
        status="pending",
    )
    db.add(visit)
    return visit, True


def _prune_stale_stays(active_stays: dict[str, dict[str, Any]], now_ts: datetime) -> None:
    stale_keys: list[str] = []
    for key, stay in active_stays.items():
        raw_last = stay.get("last_seen_at")
        if not isinstance(raw_last, str):
            stale_keys.append(key)
            continue
        try:
            last_seen = _ensure_utc(datetime.fromisoformat(raw_last))
        except ValueError:
            stale_keys.append(key)
            continue
        ttl = timedelta(hours=12) if stay.get("from_transition") else STALE_STAY_TIMEOUT
        if (now_ts - last_seen) > ttl:
            stale_keys.append(key)
    for key in stale_keys:
        active_stays.pop(key, None)


def _update_last_position(
    state: dict[str, Any],
    *,
    latitude: float,
    longitude: float,
    accuracy_meters: float | None,
    timestamp: datetime,
    source: str,
) -> None:
    existing = state.get("last_position")
    if isinstance(existing, dict) and isinstance(existing.get("recorded_at"), str):
        try:
            existing_ts = _ensure_utc(datetime.fromisoformat(existing["recorded_at"]))
            if timestamp < existing_ts:
                return
        except ValueError:
            pass

    state["last_position"] = {
        "latitude": float(latitude),
        "longitude": float(longitude),
        "accuracy_meters": float(accuracy_meters) if accuracy_meters is not None else None,
        "recorded_at": timestamp.isoformat(),
        "source": source,
    }


def ingest_ping(
    db: Session,
    *,
    latitude: float,
    longitude: float,
    timestamp: datetime,
    source: str = "owntracks",
    accuracy_meters: float | None = None,
    velocity_kmh: float | None = None,
    event_type: str = "location",
    transition_event: str | None = None,
    confirm_immediately: bool = False,
) -> dict[str, Any]:
    """Process a single location ping against open geolocated tasks without storing GPS history."""
    ts = _ensure_utc(timestamp)
    cfg = get_location_settings(db)
    state = get_tracking_state(db)
    active_stays: dict[str, dict[str, Any]] = state["active_stays"]

    _update_last_position(
        state,
        latitude=latitude,
        longitude=longitude,
        accuracy_meters=accuracy_meters,
        timestamp=ts,
        source=source,
    )
    _prune_stale_stays(active_stays, ts)

    if not confirm_immediately and (
        (accuracy_meters is not None and accuracy_meters > MAX_ACCURACY_METERS)
        or (velocity_kmh is not None and velocity_kmh > MAX_TRANSIT_VELOCITY_KMH)
    ):
        save_tracking_state(db, state, commit=True)
        return {
            "last_position": state["last_position"],
            "matched_count": 0,
            "pending_visits": [],
        }

    targets = _load_open_target_groups(db, default_radius_meters=cfg["default_radius_meters"])
    for stale_key in list(active_stays.keys()):
        if stale_key not in targets:
            active_stays.pop(stale_key, None)

    matched_visits: list[LocationVisit] = []
    min_dwell = cfg["min_dwell_seconds"]
    cooldown = cfg["revisit_cooldown_minutes"]
    normalized_transition = transition_event.lower() if transition_event else None

    for target_key, target in targets.items():
        distance = haversine_meters(latitude, longitude, target.latitude, target.longitude)
        inside = distance <= target.radius_meters

        if confirm_immediately:
            if inside:
                for task in target.tasks:
                    visit, _ = _record_visit_for_task(
                        db,
                        task=task,
                        target=target,
                        source=source,
                        arrived_at=ts,
                        departed_at=ts,
                        dwell_seconds=0,
                        min_distance_meters=round(distance, 2),
                        check_ts=ts,
                        revisit_cooldown_minutes=cooldown,
                    )
                    if visit is not None:
                        matched_visits.append(visit)
            else:
                active_stays.pop(target_key, None)
            continue

        if event_type == "transition":
            if normalized_transition == "enter":
                if inside:
                    existing_stay = active_stays.get(target_key)
                    if existing_stay is None:
                        active_stays[target_key] = {
                            "first_seen_at": ts.isoformat(),
                            "last_seen_at": ts.isoformat(),
                            "min_distance_meters": round(distance, 2),
                            "ping_count": 1,
                            "from_transition": True,
                        }
                    else:
                        prev_last = _ensure_utc(
                            datetime.fromisoformat(existing_stay["last_seen_at"])
                        )
                        existing_stay["last_seen_at"] = max(ts, prev_last).isoformat()
                        existing_stay["min_distance_meters"] = round(
                            min(float(existing_stay["min_distance_meters"]), distance), 2
                        )
                        existing_stay["ping_count"] = int(existing_stay.get("ping_count", 1)) + 1
                        existing_stay["from_transition"] = True
                else:
                    active_stays.pop(target_key, None)
            elif normalized_transition == "leave":
                stay = active_stays.pop(target_key, None)
                if stay is not None:
                    first_seen = _ensure_utc(datetime.fromisoformat(stay["first_seen_at"]))
                    dwell_seconds = int((ts - first_seen).total_seconds())
                    if dwell_seconds >= min_dwell:
                        min_dist = round(
                            min(float(stay.get("min_distance_meters", distance)), distance), 2
                        )
                        for task in target.tasks:
                            visit, _ = _record_visit_for_task(
                                db,
                                task=task,
                                target=target,
                                source=source,
                                arrived_at=first_seen,
                                departed_at=ts,
                                dwell_seconds=dwell_seconds,
                                min_distance_meters=min_dist,
                                check_ts=ts,
                                revisit_cooldown_minutes=cooldown,
                            )
                            if visit is not None:
                                matched_visits.append(visit)
            continue

        # Standard location ping
        if inside:
            stay = active_stays.get(target_key)
            if stay is None:
                active_stays[target_key] = {
                    "first_seen_at": ts.isoformat(),
                    "last_seen_at": ts.isoformat(),
                    "min_distance_meters": round(distance, 2),
                    "ping_count": 1,
                }
            else:
                first_seen = _ensure_utc(datetime.fromisoformat(stay["first_seen_at"]))
                if ts < first_seen:
                    # Do not let delayed out-of-order pings inflate stay duration
                    continue
                prev_last = _ensure_utc(datetime.fromisoformat(stay["last_seen_at"]))
                effective_last = max(ts, prev_last)
                dwell_seconds = int((effective_last - first_seen).total_seconds())
                ping_count = int(stay.get("ping_count", 1)) + 1
                min_dist = round(
                    min(float(stay.get("min_distance_meters", distance)), distance), 2
                )
                stay["last_seen_at"] = effective_last.isoformat()
                stay["min_distance_meters"] = min_dist
                stay["ping_count"] = ping_count

                if ping_count >= 2 and dwell_seconds >= min_dwell:
                    for task in target.tasks:
                        visit, _ = _record_visit_for_task(
                            db,
                            task=task,
                            target=target,
                            source=source,
                            arrived_at=first_seen,
                            departed_at=effective_last,
                            dwell_seconds=dwell_seconds,
                            min_distance_meters=min_dist,
                            check_ts=effective_last,
                            revisit_cooldown_minutes=cooldown,
                        )
                        if visit is not None:
                            matched_visits.append(visit)
        else:
            active_stays.pop(target_key, None)

    db.flush()
    save_tracking_state(db, state, commit=False)
    db.commit()
    for visit in matched_visits:
        db.refresh(visit)

    return {
        "last_position": state["last_position"],
        "matched_count": len(matched_visits),
        "pending_visits": matched_visits,
    }


def match_visit_segments(
    db: Session,
    segments: list[VisitSegment],
    *,
    source: str = "google_timeline",
) -> dict[str, int]:
    """Match pre-computed visit segments against open geolocated tasks."""
    cfg = get_location_settings(db)
    min_dwell = cfg["min_dwell_seconds"]
    cooldown = cfg["revisit_cooldown_minutes"]
    targets = _load_open_target_groups(db, default_radius_meters=cfg["default_radius_meters"])

    visits_matched = 0
    pending_created = 0

    for seg in sorted(segments, key=lambda s: _ensure_utc(s.start_at)):
        start_utc = _ensure_utc(seg.start_at)
        end_utc = _ensure_utc(seg.end_at)
        dwell_seconds = int((end_utc - start_utc).total_seconds())
        if dwell_seconds < min_dwell:
            continue

        for target in targets.values():
            distance = haversine_meters(
                seg.latitude, seg.longitude, target.latitude, target.longitude
            )
            if distance <= target.radius_meters:
                for task in target.tasks:
                    visit, created = _record_visit_for_task(
                        db,
                        task=task,
                        target=target,
                        source=source,
                        arrived_at=start_utc,
                        departed_at=end_utc,
                        dwell_seconds=dwell_seconds,
                        min_distance_meters=round(distance, 2),
                        check_ts=end_utc,
                        revisit_cooldown_minutes=cooldown,
                    )
                    if visit is not None:
                        visits_matched += 1
                    if created:
                        pending_created += 1

    db.commit()
    return {
        "visits_matched": visits_matched,
        "pending_created": pending_created,
    }
