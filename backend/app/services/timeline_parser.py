import math
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any


@dataclass(frozen=True)
class VisitSegment:
    """Parsed visit time window and coordinates from Google Timeline exports."""

    latitude: float
    longitude: float
    start_at: datetime
    end_at: datetime
    place_name: str | None = None


def _ensure_utc(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        return dt.replace(tzinfo=UTC)
    return dt.astimezone(UTC)


def _valid_coords(lat: float, lng: float) -> tuple[float, float] | None:
    if not (math.isfinite(lat) and math.isfinite(lng)):
        return None
    if not (-90.0 <= lat <= 90.0 and -180.0 <= lng <= 180.0):
        return None
    return lat, lng


def _parse_lat_lng(raw: Any) -> tuple[float, float] | None:
    if isinstance(raw, str):
        text = raw.strip()
        if text.lower().startswith("geo:"):
            text = text[4:].split(";", 1)[0].split("?", 1)[0].strip()
        text = text.replace("°", "")
        parts = [p.strip() for p in text.split(",")]
        if len(parts) < 2:
            return None
        try:
            return _valid_coords(float(parts[0]), float(parts[1]))
        except ValueError:
            return None

    if isinstance(raw, dict):
        if "latLng" in raw:
            parsed = _parse_lat_lng(raw.get("latLng"))
            if parsed is not None:
                return parsed
        if "latitudeE7" in raw and "longitudeE7" in raw:
            try:
                lat = float(raw["latitudeE7"]) / 1e7
                lng = float(raw["longitudeE7"]) / 1e7
                return _valid_coords(lat, lng)
            except (TypeError, ValueError):
                return None
        lat_val = raw.get("latitude", raw.get("lat"))
        lng_val = raw.get("longitude", raw.get("lng", raw.get("lon")))
        if lat_val is not None and lng_val is not None:
            try:
                return _valid_coords(float(lat_val), float(lng_val))
            except (TypeError, ValueError):
                return None

    return None


def _parse_timestamp(raw: Any) -> datetime | None:
    if raw is None:
        return None
    if isinstance(raw, (int, float)) and not isinstance(raw, bool):
        if not math.isfinite(raw):
            return None
        # Heuristic: values >= 1e11 are milliseconds since epoch
        seconds = raw / 1000.0 if abs(raw) >= 1e11 else float(raw)
        try:
            return datetime.fromtimestamp(seconds, tz=UTC)
        except (OSError, OverflowError, ValueError):
            return None

    if isinstance(raw, str):
        text = raw.strip()
        if not text:
            return None
        if text.isdigit():
            return _parse_timestamp(int(text))
        try:
            return _ensure_utc(datetime.fromisoformat(text))
        except ValueError:
            return None

    return None


def _parse_semantic_segment(item: dict[str, Any]) -> VisitSegment | None:
    visit = item.get("visit")
    if not isinstance(visit, dict):
        return None

    top_candidate = visit.get("topCandidate")
    top_dict = top_candidate if isinstance(top_candidate, dict) else {}

    coords = (
        _parse_lat_lng(top_dict.get("placeLocation"))
        or _parse_lat_lng(visit.get("placeLocation"))
    )
    if coords is None:
        return None

    start_at = _parse_timestamp(item.get("startTime") or item.get("startTimeMs"))
    end_at = _parse_timestamp(item.get("endTime") or item.get("endTimeMs"))
    if start_at is None or end_at is None or end_at < start_at:
        return None

    raw_type = top_dict.get("semanticType")
    place_name = raw_type.strip() or None if isinstance(raw_type, str) else None

    return VisitSegment(
        latitude=coords[0],
        longitude=coords[1],
        start_at=start_at,
        end_at=end_at,
        place_name=place_name,
    )


def _parse_legacy_place_visit(obj: dict[str, Any]) -> VisitSegment | None:
    place_visit = obj.get("placeVisit")
    if not isinstance(place_visit, dict):
        return None

    location = place_visit.get("location")
    if not isinstance(location, dict):
        return None

    coords = _parse_lat_lng(location)
    if coords is None:
        return None

    duration = place_visit.get("duration")
    dur_dict = duration if isinstance(duration, dict) else {}

    start_at = _parse_timestamp(
        dur_dict.get("startTimestamp")
        or dur_dict.get("startTimestampMs")
        or place_visit.get("startTimestamp")
        or place_visit.get("startTimestampMs")
    )
    end_at = _parse_timestamp(
        dur_dict.get("endTimestamp")
        or dur_dict.get("endTimestampMs")
        or place_visit.get("endTimestamp")
        or place_visit.get("endTimestampMs")
    )
    if start_at is None or end_at is None or end_at < start_at:
        return None

    raw_name = location.get("name") or location.get("address")
    place_name = str(raw_name).strip() if isinstance(raw_name, str) and raw_name.strip() else None

    return VisitSegment(
        latitude=coords[0],
        longitude=coords[1],
        start_at=start_at,
        end_at=end_at,
        place_name=place_name,
    )


def parse_google_timeline_json(
    payload: dict[str, Any] | list[Any],
    *,
    days: int = 7,
    now: datetime | None = None,
) -> tuple[int, list[VisitSegment]]:
    """Parse on-device (`semanticSegments`) or legacy Takeout (`timelineObjects`) Timeline JSON."""
    if not isinstance(payload, (dict, list)):
        raise ValueError("Il file Timeline deve contenere un oggetto o array JSON")

    clamped_days = max(1, min(30, int(days)))
    now_utc = _ensure_utc(now or datetime.now(UTC))
    cutoff = now_utc - timedelta(days=clamped_days)

    segments_scanned = 0
    visits: list[VisitSegment] = []

    if isinstance(payload, list):
        semantic_items: list[Any] = [
            item for item in payload if isinstance(item, dict) and "placeVisit" not in item
        ]
        legacy_items: list[Any] = [
            item for item in payload if isinstance(item, dict) and "placeVisit" in item
        ]
    else:
        raw_semantic = payload.get("semanticSegments")
        semantic_items = raw_semantic if isinstance(raw_semantic, list) else []
        raw_legacy = payload.get("timelineObjects")
        legacy_items = raw_legacy if isinstance(raw_legacy, list) else []

    for item in semantic_items:
        if not isinstance(item, dict):
            continue
        segments_scanned += 1
        seg = _parse_semantic_segment(item)
        if seg is not None and seg.end_at >= cutoff:
            visits.append(seg)

    for obj in legacy_items:
        if not isinstance(obj, dict):
            continue
        segments_scanned += 1
        seg = _parse_legacy_place_visit(obj)
        if seg is not None and seg.end_at >= cutoff:
            visits.append(seg)

    return segments_scanned, visits
