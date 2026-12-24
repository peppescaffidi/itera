from typing import Any

import httpx

from app.core.config import settings
from app.schemas.location import PlaceSearchResultOut

GOOGLE_PLACES_SEARCH_URL = "https://places.googleapis.com/v1/places:searchText"
PHOTON_SEARCH_URL = "https://photon.komoot.io/api/"


class GeocodingError(Exception):
    """Raised when an upstream geocoding provider fails or returns invalid data."""


def get_active_places_provider() -> str:
    """Return the active geocoding provider based on server configuration."""
    return "google_places" if settings.google_places_api_key.strip() else "photon"


def _format_photon_address(props: dict[str, Any]) -> tuple[str | None, str | None]:
    street = props.get("street")
    housenumber = props.get("housenumber")
    street_line = " ".join(str(p) for p in (street, housenumber) if p)

    locality = (
        props.get("city")
        or props.get("town")
        or props.get("village")
        or props.get("municipality")
    )
    postcode_city = " ".join(str(p) for p in (props.get("postcode"), locality) if p)

    raw_parts = [
        street_line,
        postcode_city,
        props.get("county"),
        props.get("state"),
        props.get("country"),
    ]
    parts = list(dict.fromkeys(str(p).strip() for p in raw_parts if p and str(p).strip()))
    address = ", ".join(parts) if parts else None

    raw_name = props.get("name")
    name = str(raw_name).strip() if raw_name else ""
    if not name:
        name = street_line or (parts[0] if parts else "")

    return (name or None), address


async def _search_google_places(
    http: httpx.AsyncClient,
    api_key: str,
    query: str,
    *,
    lat: float | None,
    lng: float | None,
    limit: int,
) -> list[PlaceSearchResultOut]:
    headers = {
        "X-Goog-Api-Key": api_key,
        "X-Goog-FieldMask": "places.id,places.displayName,places.formattedAddress,places.location",
        "Content-Type": "application/json",
    }
    body: dict[str, Any] = {
        "textQuery": query,
        "languageCode": "it",
        "maxResultCount": limit,
    }
    if lat is not None and lng is not None:
        body["locationBias"] = {
            "circle": {
                "center": {"latitude": lat, "longitude": lng},
                "radius": 25000.0,
            }
        }

    try:
        resp = await http.post(GOOGLE_PLACES_SEARCH_URL, headers=headers, json=body)
    except httpx.HTTPError as exc:
        raise GeocodingError(f"Errore di connessione verso Google Places: {exc}") from exc

    if resp.status_code >= 400:
        raise GeocodingError(
            f"Errore Google Places ({resp.status_code}): {resp.text[:300]}"
        )

    try:
        data = resp.json()
    except ValueError as exc:
        raise GeocodingError("Risposta JSON non valida da Google Places.") from exc

    results: list[PlaceSearchResultOut] = []
    for item in data.get("places") or []:
        location = item.get("location") or {}
        item_lat = location.get("latitude")
        item_lng = location.get("longitude")
        if item_lat is None or item_lng is None:
            continue

        display_name = item.get("displayName")
        if isinstance(display_name, dict):
            name = str(display_name.get("text") or "").strip()
        elif isinstance(display_name, str):
            name = display_name.strip()
        else:
            name = ""

        address = item.get("formattedAddress")
        address_str = str(address).strip() if address else None
        results.append(
            PlaceSearchResultOut(
                provider="google_places",
                external_place_id=str(item["id"]) if item.get("id") else None,
                name=name or address_str or query,
                address=address_str,
                latitude=float(item_lat),
                longitude=float(item_lng),
            )
        )
    return results


async def _search_photon(
    http: httpx.AsyncClient,
    query: str,
    *,
    lat: float | None,
    lng: float | None,
    limit: int,
) -> list[PlaceSearchResultOut]:
    params: dict[str, Any] = {
        "q": query,
        "limit": limit,
        "lang": "it",
    }
    if lat is not None and lng is not None:
        params["lat"] = lat
        params["lon"] = lng

    headers = {"User-Agent": "PersonalGTD/1.0"}
    try:
        resp = await http.get(PHOTON_SEARCH_URL, params=params, headers=headers)
        if resp.status_code == 400:
            fallback_params = {k: v for k, v in params.items() if k != "lang"}
            resp = await http.get(PHOTON_SEARCH_URL, params=fallback_params, headers=headers)
    except httpx.HTTPError as exc:
        raise GeocodingError(f"Errore di connessione verso Photon: {exc}") from exc

    if resp.status_code >= 400:
        raise GeocodingError(f"Errore Photon ({resp.status_code}): {resp.text[:300]}")

    try:
        data = resp.json()
    except ValueError as exc:
        raise GeocodingError("Risposta JSON non valida da Photon.") from exc

    results: list[PlaceSearchResultOut] = []
    for feature in data.get("features") or []:
        geometry = feature.get("geometry") or {}
        coords = geometry.get("coordinates") or []
        if len(coords) < 2:
            continue
        item_lng, item_lat = float(coords[0]), float(coords[1])

        props = feature.get("properties") or {}
        osm_type = props.get("osm_type")
        osm_id = props.get("osm_id")
        if osm_type and osm_id is not None:
            ext_id: str | None = f"{osm_type}:{osm_id}"
        elif osm_id is not None:
            ext_id = str(osm_id)
        else:
            ext_id = None

        name, address = _format_photon_address(props)
        results.append(
            PlaceSearchResultOut(
                provider="photon",
                external_place_id=ext_id,
                name=name or address or query,
                address=address,
                latitude=item_lat,
                longitude=item_lng,
            )
        )
    return results


async def search_places(
    query: str,
    *,
    lat: float | None = None,
    lng: float | None = None,
    limit: int = 6,
    client: httpx.AsyncClient | None = None,
) -> tuple[str, list[PlaceSearchResultOut]]:
    """Search places/addresses via Google Places API (New) or Photon OSM fallback."""
    cleaned_query = query.strip()
    api_key = settings.google_places_api_key.strip()
    provider = "google_places" if api_key else "photon"
    if not cleaned_query:
        return provider, []

    owns_client = client is None
    http = client or httpx.AsyncClient(timeout=15.0)
    try:
        if api_key:
            results = await _search_google_places(
                http, api_key, cleaned_query, lat=lat, lng=lng, limit=limit
            )
            return "google_places", results
        results = await _search_photon(http, cleaned_query, lat=lat, lng=lng, limit=limit)
        return "photon", results
    finally:
        if owns_client:
            await http.aclose()
