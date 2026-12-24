import uuid
from datetime import UTC, datetime

import httpx
import pytest
from alembic.config import Config
from sqlalchemy import create_engine, inspect

from alembic import command
from app.core.config import settings
from app.models.location import LocationVisit
from app.schemas.place import derive_monogram, slugify_place_name
from app.services.geocoding import GeocodingError, search_places
from app.services.quick_parser import AreaRef, PlaceRef, QuickAddParser


def test_alembic_0005_upgrade_and_downgrade(tmp_path):
    db_file = tmp_path / "alembic_0005.db"
    db_url = f"sqlite:///{db_file}"

    cfg = Config("alembic.ini")
    cfg.set_main_option("sqlalchemy.url", db_url)
    command.upgrade(cfg, "head")

    engine = create_engine(db_url)
    inspector = inspect(engine)
    tables = set(inspector.get_table_names())
    assert {"places", "location_visits"}.issubset(tables)

    place_cols = {c["name"] for c in inspector.get_columns("places")}
    assert {
        "id",
        "name",
        "slug",
        "address",
        "latitude",
        "longitude",
        "radius_meters",
        "monogram",
        "color",
        "area_id",
        "external_place_id",
        "is_archived",
        "created_at",
        "updated_at",
    }.issubset(place_cols)

    visit_cols = {c["name"] for c in inspector.get_columns("location_visits")}
    assert {
        "id",
        "task_id",
        "place_id",
        "location_label",
        "latitude",
        "longitude",
        "source",
        "arrived_at",
        "departed_at",
        "dwell_seconds",
        "min_distance_meters",
        "status",
        "resolved_at",
        "followup_task_id",
        "created_at",
        "updated_at",
    }.issubset(visit_cols)
    visit_indexes = {idx["name"] for idx in inspector.get_indexes("location_visits")}
    assert {
        "ix_location_visits_task_id",
        "ix_location_visits_place_id",
        "ix_location_visits_status",
    }.issubset(visit_indexes)

    task_cols = {c["name"] for c in inspector.get_columns("tasks")}
    assert {
        "place_id",
        "location_name",
        "location_address",
        "location_lat",
        "location_lng",
        "location_radius_meters",
        "location_monogram",
    }.issubset(task_cols)
    task_indexes = {idx["name"] for idx in inspector.get_indexes("tasks")}
    assert "ix_tasks_place_id" in task_indexes
    engine.dispose()

    # Verify clean downgrade back to 0004 and re-upgrade to head
    command.downgrade(cfg, "0004_recurring_tasks")
    engine_down = create_engine(db_url)
    insp_down = inspect(engine_down)
    tables_down = set(insp_down.get_table_names())
    assert "places" not in tables_down
    assert "location_visits" not in tables_down
    task_cols_down = {c["name"] for c in insp_down.get_columns("tasks")}
    assert "place_id" not in task_cols_down
    assert "location_lat" not in task_cols_down
    engine_down.dispose()

    command.upgrade(cfg, "head")
    engine_reup = create_engine(db_url)
    assert {"places", "location_visits"}.issubset(set(inspect(engine_reup).get_table_names()))
    engine_reup.dispose()


def test_place_slug_and_monogram_helpers():
    assert slugify_place_name("Comune di Torrenova") == "comune-di-torrenova"
    assert slugify_place_name("Caffè & Università!") == "caffe-universita"
    assert slugify_place_name("   ---   ") == "luogo"

    assert derive_monogram("Comune di Torrenova") == "C"
    assert derive_monogram("Ufficio") == "U"
    assert derive_monogram("  àncora  ") == "A"
    assert derive_monogram("...") == "L"


def test_places_crud_open_counts_and_delete(client):
    areas = client.get("/api/v1/areas").json()
    home_id = areas[0]["id"]
    lavoro_id = areas[1]["id"]

    # Create without slug or monogram -> auto-generated
    res1 = client.post(
        "/api/v1/places",
        json={
            "name": "Comune di Torrenova",
            "address": "Via Nazionale 1, Torrenova",
            "latitude": 38.091,
            "longitude": 14.682,
            "area_id": lavoro_id,
        },
    )
    assert res1.status_code == 201
    p1 = res1.json()
    assert p1["slug"] == "comune-di-torrenova"
    assert p1["monogram"] == "C"
    assert p1["radius_meters"] == 150
    assert p1["area_name"] == "Lavoro"
    assert p1["open_task_count"] == 0
    assert p1["is_archived"] is False

    # Create duplicate name without slug -> unique suffixed slug
    res2 = client.post(
        "/api/v1/places",
        json={
            "name": "Comune di Torrenova",
            "latitude": 38.092,
            "longitude": 14.683,
            "monogram": "CT",
        },
    )
    assert res2.status_code == 201
    p2 = res2.json()
    assert p2["slug"] == "comune-di-torrenova-2"
    assert p2["monogram"] == "CT"

    # Explicit duplicate slug -> 409
    dup_res = client.post(
        "/api/v1/places",
        json={
            "name": "Altro",
            "slug": "comune-di-torrenova",
            "latitude": 38.0,
            "longitude": 14.0,
        },
    )
    assert dup_res.status_code == 409

    # Validation errors
    assert (
        client.post(
            "/api/v1/places",
            json={"name": "   ", "latitude": 38.0, "longitude": 14.0},
        ).status_code
        == 422
    )
    assert (
        client.post(
            "/api/v1/places",
            json={"name": "Bad Lat", "latitude": 95.0, "longitude": 14.0},
        ).status_code
        == 422
    )
    assert (
        client.post(
            "/api/v1/places",
            json={"name": "Bad Radius", "latitude": 38.0, "longitude": 14.0, "radius_meters": 10},
        ).status_code
        == 422
    )
    assert (
        client.post(
            "/api/v1/places",
            json={
                "name": "Bad Area",
                "latitude": 38.0,
                "longitude": 14.0,
                "area_id": str(uuid.uuid4()),
            },
        ).status_code
        == 404
    )

    # Create open + done tasks for p1 and verify open_task_count
    t_open = client.post(
        "/api/v1/tasks", json={"title": "Protocollo", "place_id": p1["id"]}
    ).json()
    t_done = client.post(
        "/api/v1/tasks", json={"title": "Ritiro già fatto", "place_id": p1["id"]}
    ).json()
    assert client.post(f"/api/v1/tasks/{t_done['id']}/complete").status_code == 200

    listed = client.get("/api/v1/places").json()
    p1_listed = next(p for p in listed if p["id"] == p1["id"])
    assert p1_listed["open_task_count"] == 1

    # Archive p2 -> hidden unless include_archived=true
    upd = client.patch(
        f"/api/v1/places/{p2['id']}",
        json={"is_archived": True, "radius_meters": 250, "color": "#ec4899", "area_id": home_id},
    )
    assert upd.status_code == 200
    assert upd.json()["is_archived"] is True
    assert upd.json()["radius_meters"] == 250
    assert upd.json()["color"] == "#ec4899"
    assert upd.json()["area_name"] == "Home"

    assert len(client.get("/api/v1/places").json()) == 1
    assert len(client.get("/api/v1/places?include_archived=true").json()) == 2

    # Delete p1 -> 204 and task remains with place_id=None
    del_res = client.delete(f"/api/v1/places/{p1['id']}")
    assert del_res.status_code == 204
    tasks_after = client.get("/api/v1/tasks?view=all").json()
    t_open_after = next(t for t in tasks_after if t["id"] == t_open["id"])
    assert t_open_after["place_id"] is None
    assert t_open_after["resolved_location"] is None


def test_task_location_resolution_filters_and_counts(client, db_session):
    areas = client.get("/api/v1/areas").json()
    home_id = areas[0]["id"]
    lavoro = areas[1]
    lavoro_id = lavoro["id"]

    place = client.post(
        "/api/v1/places",
        json={
            "name": "Ufficio",
            "slug": "ufficio",
            "address": "Via Roma 10",
            "latitude": 38.11,
            "longitude": 14.77,
            "radius_meters": 180,
            "monogram": "U",
            "area_id": lavoro_id,
        },
    ).json()

    place_custom_color = client.post(
        "/api/v1/places",
        json={
            "name": "Banca",
            "slug": "banca",
            "latitude": 38.15,
            "longitude": 14.75,
            "color": "#22c55e",
            "area_id": lavoro_id,
        },
    ).json()

    # 1. Task linked to saved place inherits area_id and resolves color from area
    t_saved = client.post(
        "/api/v1/tasks",
        json={
            "title": "Firmare contratto",
            "place_id": place["id"],
            "location_monogram": "Kk",
        },
    )
    assert t_saved.status_code == 201
    ts = t_saved.json()
    assert ts["status"] == "active"
    assert ts["area_id"] == lavoro_id
    assert ts["place"]["id"] == place["id"]
    assert ts["resolved_location"] == {
        "label": "Ufficio",
        "address": "Via Roma 10",
        "latitude": 38.11,
        "longitude": 14.77,
        "radius_meters": 180,
        "monogram": "Kk",
        "color": lavoro["color"],
        "place_id": place["id"],
        "is_saved_place": True,
    }

    # Place explicit color takes priority over area color
    t_colored = client.post(
        "/api/v1/tasks",
        json={"title": "Bonifico", "place_id": place_custom_color["id"]},
    ).json()
    assert t_colored["resolved_location"]["color"] == "#22c55e"

    # 2. Task with ad-hoc location
    t_adhoc = client.post(
        "/api/v1/tasks",
        json={
            "title": "Spedire raccomandata",
            "area_id": home_id,
            "location_name": "Posta Centrale",
            "location_address": "Piazza Duomo 3",
            "location_lat": 38.12,
            "location_lng": 14.78,
            "location_radius_meters": 120,
        },
    )
    assert t_adhoc.status_code == 201
    ta = t_adhoc.json()
    assert ta["status"] == "active"
    assert ta["resolved_location"]["is_saved_place"] is False
    assert ta["resolved_location"]["label"] == "Posta Centrale"
    assert ta["resolved_location"]["monogram"] == "P"
    assert ta["resolved_location"]["radius_meters"] == 120
    assert ta["resolved_location"]["color"] == areas[0]["color"]

    # 3. Task without location
    t_plain = client.post("/api/v1/tasks", json={"title": "Chiamare Marco"}).json()
    assert t_plain["resolved_location"] is None

    # 4. Partial coordinates & unknown place_id rejected
    assert (
        client.post(
            "/api/v1/tasks",
            json={"title": "Bad", "location_lat": 38.1},
        ).status_code
        == 422
    )
    assert (
        client.post(
            "/api/v1/tasks",
            json={"title": "Bad Place", "place_id": str(uuid.uuid4())},
        ).status_code
        == 404
    )
    assert (
        client.patch(
            f"/api/v1/tasks/{t_plain['id']}",
            json={"location_lng": 14.5},
        ).status_code
        == 422
    )

    # 5. Filters: has_location and place_id
    loc_true = client.get("/api/v1/tasks?has_location=true").json()
    assert {t["id"] for t in loc_true} == {ts["id"], t_colored["id"], ta["id"]}

    loc_false = client.get("/api/v1/tasks?has_location=false").json()
    assert [t["id"] for t in loc_false] == [t_plain["id"]]

    by_place = client.get(f"/api/v1/tasks?place_id={place['id']}").json()
    assert [t["id"] for t in by_place] == [ts["id"]]

    # 6. Switch ad-hoc task to saved place via PATCH -> clears stale ad-hoc fields
    switched = client.patch(
        f"/api/v1/tasks/{ta['id']}",
        json={"place_id": place["id"]},
    )
    assert switched.status_code == 200
    sw_data = switched.json()
    assert sw_data["place_id"] == place["id"]
    assert sw_data["location_lat"] is None
    assert sw_data["resolved_location"]["label"] == "Ufficio"
    assert sw_data["resolved_location"]["is_saved_place"] is True

    # 7. Counts: geolocated_open and pending_visits (only for open tasks)
    t_closed_loc = client.post(
        "/api/v1/tasks",
        json={"title": "Già fatto", "place_id": place["id"], "status": "done"},
    ).json()

    db_session.add(
        LocationVisit(
            task_id=uuid.UUID(ts["id"]),
            place_id=uuid.UUID(place["id"]),
            location_label="Ufficio",
            latitude=38.11,
            longitude=14.77,
            source="owntracks",
            arrived_at=datetime.now(UTC),
            dwell_seconds=180,
            status="pending",
        )
    )
    # Pending visit on a DONE task should not count in pending_visits
    db_session.add(
        LocationVisit(
            task_id=uuid.UUID(t_closed_loc["id"]),
            place_id=uuid.UUID(place["id"]),
            location_label="Ufficio",
            latitude=38.11,
            longitude=14.77,
            source="owntracks",
            arrived_at=datetime.now(UTC),
            dwell_seconds=180,
            status="pending",
        )
    )
    # Resolved visit should not count in pending_visits
    db_session.add(
        LocationVisit(
            task_id=uuid.UUID(ta["id"]),
            place_id=uuid.UUID(place["id"]),
            location_label="Ufficio",
            latitude=38.11,
            longitude=14.77,
            source="owntracks",
            arrived_at=datetime.now(UTC),
            dwell_seconds=180,
            status="not_yet",
        )
    )
    db_session.commit()

    counts = client.get("/api/v1/tasks/counts").json()
    assert counts["geolocated_open"] == 3
    assert counts["pending_visits"] == 1

    # Complete recurring task with location -> next occurrence inherits place_id
    rec_task = client.post(
        "/api/v1/tasks",
        json={
            "title": "Ritiro settimanale",
            "place_id": place["id"],
            "recurrence_rule": {"frequency": "weekly"},
        },
    ).json()
    assert client.post(f"/api/v1/tasks/{rec_task['id']}/complete").status_code == 200
    all_tasks = client.get("/api/v1/tasks?view=all").json()
    child = next(t for t in all_tasks if t["recurrence_parent_id"] == rec_task["id"])
    assert child["place_id"] == place["id"]


def test_quick_parser_places_and_reserved_statuses():
    home_id = uuid.uuid4()
    lavoro_id = uuid.uuid4()
    areas = [
        AreaRef(id=home_id, name="Home", slug="home"),
        AreaRef(id=lavoro_id, name="Lavoro", slug="lavoro"),
    ]
    comune_id = uuid.uuid4()
    ufficio_id = uuid.uuid4()
    bar_id = uuid.uuid4()
    bar_sport_id = uuid.uuid4()
    places = [
        PlaceRef(
            id=bar_sport_id,
            name="Bar Sport",
            slug="bar-sport",
            monogram="B",
            area_id=home_id,
        ),
        PlaceRef(
            id=bar_id,
            name="Bar",
            slug="bar",
            monogram="B",
            area_id=home_id,
        ),
        PlaceRef(
            id=comune_id,
            name="Comune di Torrenova",
            slug="comune-di-torrenova",
            monogram="C",
            area_id=lavoro_id,
        ),
        PlaceRef(
            id=ufficio_id,
            name="Ufficio",
            slug="ufficio",
            monogram="U",
            area_id=None,
        ),
    ]
    parser = QuickAddParser(areas=areas, projects=[], places=places)

    # Reserved status tokens remain intact
    res_wait = parser.parse("Risposta commercialista @attesa #Lavoro")
    assert res_wait.status == "waiting_for"
    assert res_wait.place_id is None
    assert res_wait.warnings == []

    res_someday = parser.parse("Viaggio @someday")
    assert res_someday.status == "someday_maybe"
    assert res_someday.place_id is None

    # Prefix / slug match inherits place.area_id and promotes status to active
    res_place = parser.parse("Collaudo pratica @comune")
    assert res_place.title == "Collaudo pratica"
    assert res_place.place_id == comune_id
    assert res_place.place_name == "Comune di Torrenova"
    assert res_place.place_monogram == "C"
    assert res_place.area_id == lavoro_id
    assert res_place.area_name == "Lavoro"
    assert res_place.status == "active"
    assert res_place.warnings == []

    # Exact slug/name takes precedence over prefix match
    res_exact = parser.parse("Caffè @bar")
    assert res_exact.place_id == bar_id

    # Quoted place name + explicit #Area override
    res_quoted = parser.parse('Portare modulo @"Comune di Torrenova" #Home')
    assert res_quoted.title == "Portare modulo"
    assert res_quoted.place_id == comune_id
    assert res_quoted.area_id == home_id
    assert res_quoted.area_name == "Home"

    # Combining @place + @attesa keeps waiting_for status
    res_combo = parser.parse("Consegna documenti @ufficio @attesa")
    assert res_combo.place_id == ufficio_id
    assert res_combo.status == "waiting_for"

    # Email address inside title is NOT parsed as @luogo
    res_email = parser.parse("Scrivere a mario@example.com domani")
    assert res_email.title == "Scrivere a mario@example.com"
    assert res_email.place_id is None
    assert res_email.warnings == []

    # Unknown @token warns and removes token cleanly
    res_unknown = parser.parse("Passare a prendere pacco @nesuno")
    assert res_unknown.title == "Passare a prendere pacco"
    assert res_unknown.place_id is None
    assert res_unknown.status == "inbox"
    assert len(res_unknown.warnings) == 1
    assert "@nesuno" in res_unknown.warnings[0]


def test_quick_add_and_parse_preview_api_with_place(client):
    areas = client.get("/api/v1/areas").json()
    lavoro_id = areas[1]["id"]
    place = client.post(
        "/api/v1/places",
        json={
            "name": "Comune di Torrenova",
            "slug": "comune",
            "latitude": 38.091,
            "longitude": 14.682,
            "area_id": lavoro_id,
        },
    ).json()

    prev = client.post(
        "/api/v1/tasks/parse-preview",
        json={"text": "Protocollo @comune !!2"},
    )
    assert prev.status_code == 200
    pdata = prev.json()
    assert pdata["title"] == "Protocollo"
    assert pdata["place_id"] == place["id"]
    assert pdata["place_name"] == "Comune di Torrenova"
    assert pdata["place_monogram"] == "C"
    assert pdata["area_id"] == lavoro_id
    assert pdata["status"] == "active"

    qa = client.post(
        "/api/v1/tasks/quick-add",
        json={"text": "Protocollo @comune !!2"},
    )
    assert qa.status_code == 201
    qtask = qa.json()["task"]
    assert qtask["place_id"] == place["id"]
    assert qtask["area_id"] == lavoro_id
    assert qtask["resolved_location"]["monogram"] == "C"

    # Archived place is ignored by QuickAddParser
    client.patch(f"/api/v1/places/{place['id']}", json={"is_archived": True})
    prev_arch = client.post(
        "/api/v1/tasks/parse-preview",
        json={"text": "Protocollo @comune"},
    ).json()
    assert prev_arch["place_id"] is None
    assert len(prev_arch["warnings"]) == 1


@pytest.mark.anyio
async def test_geocoding_service_google_places_and_photon_fallback(monkeypatch):
    # 1. Google Places API (New) when key is set
    monkeypatch.setattr(settings, "google_places_api_key", "test-google-key")

    captured_google: dict = {}

    def google_handler(request: httpx.Request) -> httpx.Response:
        captured_google["url"] = str(request.url)
        captured_google["headers"] = dict(request.headers)
        captured_google["body"] = request.content.decode()
        return httpx.Response(
            200,
            json={
                "places": [
                    {
                        "id": "ChIJ123",
                        "displayName": {"text": "Comune di Torrenova"},
                        "formattedAddress": "Via Nazionale 1, 98070 Torrenova ME",
                        "location": {"latitude": 38.091, "longitude": 14.682},
                    }
                ]
            },
        )

    g_client = httpx.AsyncClient(transport=httpx.MockTransport(google_handler))
    provider, results = await search_places(
        "Comune di Torrenova", lat=38.1, lng=14.7, client=g_client
    )
    await g_client.aclose()

    assert provider == "google_places"
    assert len(results) == 1
    assert results[0].external_place_id == "ChIJ123"
    assert results[0].name == "Comune di Torrenova"
    assert results[0].address == "Via Nazionale 1, 98070 Torrenova ME"
    assert results[0].latitude == 38.091
    assert results[0].longitude == 14.682
    assert captured_google["headers"]["x-goog-api-key"] == "test-google-key"
    assert "places.location" in captured_google["headers"]["x-goog-fieldmask"]
    assert '"locationBias"' in captured_google["body"]

    # 2. Photon fallback when Google key is empty (including lang=it -> 400 retry without lang)
    monkeypatch.setattr(settings, "google_places_api_key", "")
    photon_calls: list[dict] = []

    def photon_handler(request: httpx.Request) -> httpx.Response:
        photon_calls.append(dict(request.url.params))
        if request.url.params.get("lang") == "it":
            return httpx.Response(400, json={"message": "language it is not supported"})
        return httpx.Response(
            200,
            json={
                "type": "FeatureCollection",
                "features": [
                    {
                        "type": "Feature",
                        "geometry": {"type": "Point", "coordinates": [14.682, 38.091]},
                        "properties": {
                            "osm_type": "N",
                            "osm_id": 999,
                            "name": "Comune di Torrenova",
                            "street": "Via Nazionale",
                            "housenumber": "1",
                            "postcode": "98070",
                            "city": "Torrenova",
                            "country": "Italia",
                        },
                    }
                ],
            },
        )

    p_client = httpx.AsyncClient(transport=httpx.MockTransport(photon_handler))
    provider_p, results_p = await search_places("Torrenova", lat=38.1, lng=14.7, client=p_client)
    await p_client.aclose()

    assert provider_p == "photon"
    assert len(photon_calls) == 2
    assert "lang" not in photon_calls[1]
    assert len(results_p) == 1
    assert results_p[0].external_place_id == "N:999"
    assert results_p[0].latitude == 38.091
    assert results_p[0].longitude == 14.682
    assert "Torrenova" in (results_p[0].address or "")

    # 3. Error wrapping (HTTP 503 and network exception)
    def failing_handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(503, text="Upstream unavailable")

    err_client = httpx.AsyncClient(transport=httpx.MockTransport(failing_handler))
    with pytest.raises(GeocodingError):
        await search_places("Torrenova", client=err_client)
    await err_client.aclose()

    def network_error_handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("Connection refused", request=request)

    net_client = httpx.AsyncClient(transport=httpx.MockTransport(network_error_handler))
    with pytest.raises(GeocodingError):
        await search_places("Torrenova", client=net_client)
    await net_client.aclose()


def test_locations_search_endpoint_and_auth_protection(client, monkeypatch):
    async def fake_search(query: str, *, lat=None, lng=None, limit=6, client=None):
        from app.schemas.location import PlaceSearchResultOut

        return "photon", [
            PlaceSearchResultOut(
                provider="photon",
                external_place_id="N:42",
                name="Piazza Duomo",
                address="Piazza Duomo, Milano",
                latitude=45.4642,
                longitude=9.19,
            )
        ]

    monkeypatch.setattr("app.api.v1.locations.search_places", fake_search)

    res = client.get("/api/v1/locations/search?q=Duomo&lat=45.46&lng=9.19")
    assert res.status_code == 200
    data = res.json()
    assert data["provider"] == "photon"
    assert len(data["results"]) == 1
    assert data["results"][0]["name"] == "Piazza Duomo"

    # Blank query & half coordinates rejected
    assert client.get("/api/v1/locations/search?q=").status_code == 422
    assert client.get("/api/v1/locations/search?q=   ").status_code == 422
    assert client.get("/api/v1/locations/search?q=Duomo&lat=45.46").status_code == 422

    # GeocodingError mapped to 502
    async def broken_search(query: str, *, lat=None, lng=None, limit=6, client=None):
        raise GeocodingError("Provider down")

    monkeypatch.setattr("app.api.v1.locations.search_places", broken_search)
    err_res = client.get("/api/v1/locations/search?q=Duomo")
    assert err_res.status_code == 502
    assert "Provider down" in err_res.json()["detail"]

    # Auth required when auth provider rejects unauthenticated requests
    from fastapi import HTTPException, status

    def _reject_unauthenticated(_req, _db):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing or invalid authorization header",
        )

    monkeypatch.setattr("app.core.extensions._auth_provider", _reject_unauthenticated)
    assert client.get("/api/v1/places").status_code == 401
    assert client.get("/api/v1/locations/search?q=Duomo").status_code == 401
