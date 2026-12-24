import base64
import json
import uuid
from datetime import UTC, datetime, timedelta

import pytest

from app.core.config import settings
from app.core.crypto import decrypt_secret
from app.core.database import get_current_user_id
from app.models.location import LocationVisit
from app.services.user_settings import get_user_setting
from app.services.location_matcher import haversine_meters, ingest_ping
from app.services.location_settings import (
    LOCATION_SETTINGS_KEY,
    LOCATION_TRACKING_STATE_KEY,
    get_tracking_state,
)
from app.services.timeline_parser import parse_google_timeline_json


def _create_place(
    client,
    *,
    name: str = "Comune di Torrenova",
    lat: float = 38.0912,
    lng: float = 14.6821,
    radius: int = 150,
    area_id: str | None = None,
) -> dict:
    payload: dict = {
        "name": name,
        "latitude": lat,
        "longitude": lng,
        "radius_meters": radius,
    }
    if area_id is not None:
        payload["area_id"] = area_id
    resp = client.post("/api/v1/places", json=payload)
    assert resp.status_code == 201, resp.text
    return resp.json()


def _create_task(client, **kwargs) -> dict:
    resp = client.post("/api/v1/tasks", json=kwargs)
    assert resp.status_code == 201, resp.text
    return resp.json()


def test_location_settings_defaults_clamping_and_token_rotation(client, db_session, monkeypatch):
    monkeypatch.setattr(settings, "google_places_api_key", "")
    res = client.get("/api/v1/locations/settings")
    assert res.status_code == 200
    data = res.json()
    assert data["enabled"] is True
    assert data["webhook_configured"] is False
    assert data["webhook_token_masked"] == ""
    assert data["webhook_url"].endswith("/api/v1/locations/webhook/owntracks")
    assert data["min_dwell_seconds"] == 120
    assert data["default_radius_meters"] == 150
    assert data["revisit_cooldown_minutes"] == 120
    assert data["places_provider"] == "photon"
    assert data["last_position"] is None

    # Update settings with out-of-range values to verify clamping
    upd = client.put(
        "/api/v1/locations/settings",
        json={
            "enabled": False,
            "min_dwell_seconds": 5,
            "default_radius_meters": 99999,
            "revisit_cooldown_minutes": 1,
        },
    )
    assert upd.status_code == 200
    upd_data = upd.json()
    assert upd_data["enabled"] is False
    assert upd_data["min_dwell_seconds"] == 30
    assert upd_data["default_radius_meters"] == 2000
    assert upd_data["revisit_cooldown_minutes"] == 15

    # Rotate webhook token and ensure it is encrypted at rest & masked on GET
    monkeypatch.setattr(settings, "google_places_api_key", "gplaces-key")
    rot = client.post("/api/v1/locations/settings/rotate-token")
    assert rot.status_code == 200
    rot_data = rot.json()
    plaintext = rot_data["webhook_token"]
    assert len(plaintext) >= 32
    assert rot_data["webhook_url"].endswith("/api/v1/locations/webhook/owntracks")
    assert rot_data["settings"]["webhook_configured"] is True
    assert rot_data["settings"]["webhook_token_masked"] != plaintext
    assert rot_data["settings"]["places_provider"] == "google_places"

    db_session.expire_all()
    row_val = get_user_setting(db_session, LOCATION_SETTINGS_KEY)
    assert row_val is not None
    encrypted = row_val["webhook_token_encrypted"]
    assert encrypted != plaintext
    assert decrypt_secret(encrypted, user_id=get_current_user_id(db_session)) == plaintext

    after_get = client.get("/api/v1/locations/settings").json()
    assert after_get["webhook_configured"] is True
    assert after_get["webhook_token_masked"] == rot_data["settings"]["webhook_token_masked"]
    assert after_get["webhook_token_masked"] != plaintext


def test_owntracks_webhook_auth_schemes_and_error_codes(client, monkeypatch):
    ping_payload = {
        "_type": "location",
        "lat": 38.0912,
        "lon": 14.6821,
        "tst": int(datetime.now(UTC).timestamp()),
        "acc": 12,
        "vel": 0,
    }

    # Unconfigured token -> 503
    r_unconf = client.post(
        "/api/v1/locations/webhook/owntracks",
        json=ping_payload,
        headers={"Authorization": "Bearer anything"},
    )
    assert r_unconf.status_code == 503

    # Rotate token
    token = client.post("/api/v1/locations/settings/rotate-token").json()["webhook_token"]

    # Webhook remains accessible when bearer auth is enforced
    from fastapi import HTTPException, status

    def _reject_unauthenticated(_req, _db):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing or invalid authorization header",
        )

    monkeypatch.setattr("app.core.extensions._auth_provider", _reject_unauthenticated)

    # Missing or wrong tokens -> 401
    assert client.post("/api/v1/locations/webhook/owntracks", json=ping_payload).status_code == 401
    assert (
        client.post(
            "/api/v1/locations/webhook/owntracks",
            json=ping_payload,
            headers={"Authorization": "Bearer wrong-token"},
        ).status_code
        == 401
    )
    assert (
        client.post(
            "/api/v1/locations/webhook/owntracks",
            json=ping_payload,
            headers={"X-Webhook-Token": "wrong-token"},
        ).status_code
        == 401
    )
    wrong_basic = base64.b64encode(b"owntracks:wrong-token").decode("ascii")
    assert (
        client.post(
            "/api/v1/locations/webhook/owntracks",
            json=ping_payload,
            headers={"Authorization": f"Basic {wrong_basic}"},
        ).status_code
        == 401
    )

    # Valid Bearer
    r_bearer = client.post(
        "/api/v1/locations/webhook/owntracks",
        json=ping_payload,
        headers={"Authorization": f"Bearer {token}"},
    )
    assert r_bearer.status_code == 200
    assert r_bearer.json() == []

    # Valid X-Webhook-Token
    r_hdr = client.post(
        "/api/v1/locations/webhook/owntracks",
        json=ping_payload,
        headers={"X-Webhook-Token": token},
    )
    assert r_hdr.status_code == 200
    assert r_hdr.json() == []

    # Valid HTTP Basic Auth (password field)
    good_basic = base64.b64encode(f"owntracks:{token}".encode()).decode("ascii")
    r_basic = client.post(
        "/api/v1/locations/webhook/owntracks",
        json=ping_payload,
        headers={"Authorization": f"Basic {good_basic}"},
    )
    assert r_basic.status_code == 200
    assert r_basic.json() == []

    # Non-location OwnTracks event types ignored gracefully with 200 []
    r_wp = client.post(
        "/api/v1/locations/webhook/owntracks",
        json={"_type": "waypoint", "desc": "Home"},
        headers={"X-Webhook-Token": token},
    )
    assert r_wp.status_code == 200
    assert r_wp.json() == []

    # Authenticated routes still require bearer auth when auth provider is active
    assert client.get("/api/v1/locations/settings").status_code == 401

    # Disable location tracking -> 503 even with valid webhook token
    monkeypatch.setattr("app.core.extensions._auth_provider", None)
    client.put("/api/v1/locations/settings", json={"enabled": False})
    r_dis = client.post(
        "/api/v1/locations/webhook/owntracks",
        json=ping_payload,
        headers={"Authorization": f"Bearer {token}"},
    )
    assert r_dis.status_code == 503


def test_location_matcher_dwell_filters_eviction_privacy_dedupe_and_cooldown(client, db_session):
    assert haversine_meters(38.0912, 14.6821, 38.0912, 14.6821) == 0.0
    assert 110_000 < haversine_meters(38.0, 14.0, 39.0, 14.0) < 112_000

    place = _create_place(client, name="Comune di Torrenova", lat=38.0912, lng=14.6821, radius=150)
    task = _create_task(client, title="Protocollare pratica", place_id=place["id"])
    token = client.post("/api/v1/locations/settings/rotate-token").json()["webhook_token"]
    headers = {"Authorization": f"Bearer {token}"}

    t0 = datetime(2026, 12, 14, 10, 0, 0, tzinfo=UTC)

    # 1. Low accuracy (> 150m) ignored for stays, though last_position updates
    r1 = client.post(
        "/api/v1/locations/webhook/owntracks",
        json={
            "_type": "location",
            "lat": 38.0912,
            "lon": 14.6821,
            "tst": int(t0.timestamp()),
            "acc": 250,
            "vel": 0,
        },
        headers=headers,
    )
    assert r1.status_code == 200
    assert client.get("/api/v1/locations/visits/pending").json()["total_pending_tasks"] == 0
    state = get_tracking_state(db_session)
    assert state["active_stays"] == {}
    assert state["last_position"]["latitude"] == pytest.approx(38.0912)

    # 2. High velocity (> 20 km/h) drive-by ignored for stays
    t1 = t0 + timedelta(seconds=30)
    client.post(
        "/api/v1/locations/webhook/owntracks",
        json={
            "_type": "location",
            "lat": 38.0912,
            "lon": 14.6821,
            "tst": int(t1.timestamp()),
            "acc": 15,
            "vel": 45,
        },
        headers=headers,
    )
    assert get_tracking_state(db_session)["active_stays"] == {}
    assert client.get("/api/v1/locations/visits/pending").json()["total_pending_tasks"] == 0

    # 3. Single accurate ping opens active_stays, does NOT create pending visit yet
    t2 = t0 + timedelta(minutes=1)
    client.post(
        "/api/v1/locations/webhook/owntracks",
        json={
            "_type": "location",
            "lat": 38.0912,
            "lon": 14.6821,
            "tst": int(t2.timestamp()),
            "acc": 10,
            "vel": 2,
        },
        headers=headers,
    )
    state = get_tracking_state(db_session)
    assert f"place:{place['id']}" in state["active_stays"]
    assert client.get("/api/v1/locations/visits/pending").json()["total_pending_tasks"] == 0

    # 4. Out-of-range ping evicts active_stays and stores zero GPS history
    t3 = t2 + timedelta(minutes=3)
    client.post(
        "/api/v1/locations/webhook/owntracks",
        json={
            "_type": "location",
            "lat": 38.1200,
            "lon": 14.7200,
            "tst": int(t3.timestamp()),
            "acc": 10,
            "vel": 0,
        },
        headers=headers,
    )
    state = get_tracking_state(db_session)
    assert state["active_stays"] == {}
    assert state["last_position"]["latitude"] == pytest.approx(38.1200)
    assert client.get("/api/v1/locations/visits/pending").json()["total_pending_tasks"] == 0

    # Verify older timestamp does NOT overwrite newer last_position
    client.post(
        "/api/v1/locations/webhook/owntracks",
        json={
            "_type": "location",
            "lat": 38.0001,
            "lon": 14.0001,
            "tst": int(t0.timestamp()),
            "acc": 10,
            "vel": 0,
        },
        headers=headers,
    )
    assert get_tracking_state(db_session)["last_position"]["latitude"] == pytest.approx(38.1200)

    # 5. Two accurate pings >= 120s apart trigger a pending visit
    t4 = t3 + timedelta(minutes=5)
    t5 = t4 + timedelta(seconds=130)
    client.post(
        "/api/v1/locations/webhook/owntracks",
        json={
            "_type": "location",
            "lat": 38.0912,
            "lon": 14.6821,
            "tst": int(t4.timestamp()),
            "acc": 12,
            "vel": 0,
        },
        headers=headers,
    )
    client.post(
        "/api/v1/locations/webhook/owntracks",
        json={
            "_type": "location",
            "lat": 38.09125,
            "lon": 14.68215,
            "tst": int(t5.timestamp()),
            "acc": 8,
            "vel": 0,
        },
        headers=headers,
    )
    pending = client.get("/api/v1/locations/visits/pending").json()
    assert pending["total_pending_tasks"] == 1
    visit_id = pending["groups"][0]["visits"][0]["visit_id"]
    assert pending["groups"][0]["visits"][0]["dwell_seconds"] == 130

    # 6. Deduplication: 3rd ping updates dwell_seconds without inserting a duplicate
    t6 = t4 + timedelta(seconds=240)
    client.post(
        "/api/v1/locations/webhook/owntracks",
        json={
            "_type": "location",
            "lat": 38.0912,
            "lon": 14.6821,
            "tst": int(t6.timestamp()),
            "acc": 5,
            "vel": 0,
        },
        headers=headers,
    )
    pending_after = client.get("/api/v1/locations/visits/pending").json()
    assert pending_after["total_pending_tasks"] == 1
    assert pending_after["groups"][0]["visits"][0]["visit_id"] == visit_id
    assert pending_after["groups"][0]["visits"][0]["dwell_seconds"] == 240

    # Privacy check: tracking state has ONLY last_position (single object) and active_stays
    db_session.expire_all()
    raw_state = get_user_setting(db_session, LOCATION_TRACKING_STATE_KEY) or {}
    assert set(raw_state.keys()) <= {"last_position", "active_stays"}

    # 7. Resolve as "not_yet" -> enforces revisit_cooldown_minutes (120m default)
    res_not_yet = client.post(
        f"/api/v1/locations/visits/{visit_id}/resolve",
        json={"action": "not_yet"},
    )
    assert res_not_yet.status_code == 200
    assert res_not_yet.json()["visit"]["status"] == "not_yet"
    assert client.get("/api/v1/locations/visits/pending").json()["total_pending_tasks"] == 0

    # Update resolved_at to a deterministic timestamp so we can test cooldown precisely
    visit_row = db_session.get(LocationVisit, uuid.UUID(visit_id))
    visit_row.resolved_at = t6
    db_session.commit()

    # Evict stay, then revisit 30 min later (within 120 min cooldown) -> suppressed
    ingest_ping(
        db_session,
        latitude=38.12,
        longitude=14.72,
        timestamp=t6 + timedelta(minutes=5),
        accuracy_meters=10,
    )
    ingest_ping(
        db_session,
        latitude=38.0912,
        longitude=14.6821,
        timestamp=t6 + timedelta(minutes=25),
        accuracy_meters=10,
    )
    ingest_ping(
        db_session,
        latitude=38.0912,
        longitude=14.6821,
        timestamp=t6 + timedelta(minutes=30),
        accuracy_meters=10,
    )
    assert client.get("/api/v1/locations/visits/pending").json()["total_pending_tasks"] == 0

    # Revisit 130 min after resolved_at (past 120 min cooldown) -> re-triggers!
    ingest_ping(
        db_session,
        latitude=38.12,
        longitude=14.72,
        timestamp=t6 + timedelta(minutes=121),
        accuracy_meters=10,
    )
    ingest_ping(
        db_session,
        latitude=38.0912,
        longitude=14.6821,
        timestamp=t6 + timedelta(minutes=125),
        accuracy_meters=10,
    )
    ingest_ping(
        db_session,
        latitude=38.0912,
        longitude=14.6821,
        timestamp=t6 + timedelta(minutes=130),
        accuracy_meters=10,
    )
    retriggered = client.get("/api/v1/locations/visits/pending").json()
    assert retriggered["total_pending_tasks"] == 1
    assert retriggered["groups"][0]["visits"][0]["task_id"] == task["id"]


def test_owntracks_enter_leave_transitions_and_stale_stay_pruning(client, db_session):
    place = _create_place(client, name="Ufficio", lat=45.4642, lng=9.1900, radius=150)
    _create_task(client, title="Firma documenti", place_id=place["id"])
    token = client.post("/api/v1/locations/settings/rotate-token").json()["webhook_token"]
    headers = {"X-Webhook-Token": token}

    t0 = datetime(2026, 12, 14, 9, 0, 0, tzinfo=UTC)
    # Enter transition opens stay
    client.post(
        "/api/v1/locations/webhook/owntracks",
        json={
            "_type": "transition",
            "event": "enter",
            "lat": 45.4642,
            "lon": 9.1900,
            "tst": int(t0.timestamp()),
            "acc": 15,
        },
        headers=headers,
    )
    assert f"place:{place['id']}" in get_tracking_state(db_session)["active_stays"]

    # Leave transition after 180s (even slightly across boundary) confirms visit & clears stay
    t_leave = t0 + timedelta(seconds=180)
    client.post(
        "/api/v1/locations/webhook/owntracks",
        json={
            "_type": "transition",
            "event": "leave",
            "lat": 45.4658,  # ~178m away on geofence edge
            "lon": 9.1900,
            "tst": int(t_leave.timestamp()),
            "acc": 15,
        },
        headers=headers,
    )
    assert get_tracking_state(db_session)["active_stays"] == {}
    pending = client.get("/api/v1/locations/visits/pending").json()
    assert pending["total_pending_tasks"] == 1
    assert pending["groups"][0]["visits"][0]["dwell_seconds"] == 180

    # Stale stay (> 30 min inactivity) is pruned and does not trigger on later arrival
    visit_id = pending["groups"][0]["visits"][0]["visit_id"]
    client.post(f"/api/v1/locations/visits/{visit_id}/resolve", json={"action": "dismiss"})

    t_stale_start = t_leave + timedelta(minutes=10)
    ingest_ping(
        db_session,
        latitude=45.4642,
        longitude=9.1900,
        timestamp=t_stale_start,
        accuracy_meters=10,
    )
    # 35 minutes later, another ping arrives -> old stay was >30m stale, so starts fresh
    ingest_ping(
        db_session,
        latitude=45.4642,
        longitude=9.1900,
        timestamp=t_stale_start + timedelta(minutes=35),
        accuracy_meters=10,
    )
    assert client.get("/api/v1/locations/visits/pending").json()["total_pending_tasks"] == 0
    assert get_tracking_state(db_session)["active_stays"][f"place:{place['id']}"]["ping_count"] == 1


def test_google_timeline_parser_and_import_endpoint(client):
    now = datetime(2026, 12, 14, 15, 0, 0, tzinfo=UTC)

    # Test both semanticSegments (degree strings + geo:) and legacy timelineObjects
    on_device_payload = {
        "semanticSegments": [
            {
                "startTime": (now - timedelta(hours=3)).isoformat(),
                "endTime": (now - timedelta(hours=2, minutes=45)).isoformat(),
                "visit": {
                    "topCandidate": {
                        "placeLocation": {"latLng": "38.0912°, 14.6821°"},
                    }
                },
            },
            {
                "startTime": (now - timedelta(days=2)).isoformat(),
                "endTime": (now - timedelta(days=2) + timedelta(minutes=10)).isoformat(),
                "visit": {
                    "topCandidate": {
                        "placeLocation": {"latLng": "geo:45.4642,9.1900"},
                    }
                },
            },
            {
                # Outside 7-day window -> filtered out
                "startTime": (now - timedelta(days=10)).isoformat(),
                "endTime": (now - timedelta(days=10) + timedelta(minutes=20)).isoformat(),
                "visit": {
                    "topCandidate": {
                        "placeLocation": {"latLng": "38.0912°, 14.6821°"},
                    }
                },
            },
            {
                # Activity segment without visit -> scanned but not a visit segment
                "startTime": (now - timedelta(hours=1)).isoformat(),
                "endTime": (now - timedelta(minutes=45)).isoformat(),
                "activity": {"distanceMeters": 1200},
            },
        ]
    }
    scanned, segments = parse_google_timeline_json(on_device_payload, days=7, now=now)
    assert scanned == 4
    assert len(segments) == 2
    assert segments[0].latitude == pytest.approx(38.0912)
    assert segments[0].longitude == pytest.approx(14.6821)
    assert segments[1].latitude == pytest.approx(45.4642)
    assert segments[1].longitude == pytest.approx(9.19)

    legacy_payload = {
        "timelineObjects": [
            {
                "placeVisit": {
                    "location": {
                        "latitudeE7": 380912000,
                        "longitudeE7": 146821000,
                        "name": "Comune di Torrenova",
                    },
                    "duration": {
                        "startTimestamp": (now - timedelta(hours=4)).isoformat(),
                        "endTimestamp": (now - timedelta(hours=3, minutes=50)).isoformat(),
                    },
                }
            },
            {
                "placeVisit": {
                    "location": {"latitudeE7": 454642000, "longitudeE7": 9190000},
                    "duration": {
                        "startTimestampMs": str(
                            int((now - timedelta(days=20)).timestamp() * 1000)
                        ),
                        "endTimestampMs": str(
                            int(
                                (now - timedelta(days=20) + timedelta(minutes=15)).timestamp()
                                * 1000
                            )
                        ),
                    },
                }
            },
        ]
    }
    scanned_leg, segs_leg = parse_google_timeline_json(legacy_payload, days=7, now=now)
    assert scanned_leg == 2
    assert len(segs_leg) == 1
    assert segs_leg[0].latitude == pytest.approx(38.0912)
    assert segs_leg[0].longitude == pytest.approx(14.6821)

    # Integration test via endpoint
    place = _create_place(client, name="Comune di Torrenova", lat=38.0912, lng=14.6821, radius=150)
    _create_task(client, title="Ritirare certificato", place_id=place["id"])

    recent_now = datetime.now(UTC)
    live_timeline = {
        "semanticSegments": [
            {
                "startTime": (recent_now - timedelta(hours=2)).isoformat(),
                "endTime": (recent_now - timedelta(hours=1, minutes=45)).isoformat(),
                "visit": {
                    "topCandidate": {
                        "placeLocation": {"latLng": "38.0912°, 14.6821°"},
                    }
                },
            },
            {
                # Only 30s dwell (< 120s min_dwell_seconds) -> ignored by matcher
                "startTime": (recent_now - timedelta(minutes=30)).isoformat(),
                "endTime": (recent_now - timedelta(minutes=29, seconds=30)).isoformat(),
                "visit": {
                    "topCandidate": {
                        "placeLocation": {"latLng": "38.0912°, 14.6821°"},
                    }
                },
            },
        ]
    }

    imp = client.post("/api/v1/locations/import/timeline?days=7", json=live_timeline)
    assert imp.status_code == 200
    imp_data = imp.json()
    assert imp_data["segments_scanned"] == 2
    assert imp_data["visits_matched"] == 1
    assert imp_data["pending_created"] == 1

    # Re-importing deduplicates cleanly
    imp2 = client.post("/api/v1/locations/import/timeline?days=7", json=live_timeline)
    assert imp2.status_code == 200
    assert imp2.json()["pending_created"] == 0

    # Invalid JSON -> 400
    bad = client.post(
        "/api/v1/locations/import/timeline",
        content=b"{not-valid-json",
        headers={"Content-Type": "application/json"},
    )
    assert bad.status_code == 400

    # Oversized payload (> 25 MB) -> 413
    oversized = b" " * (25 * 1024 * 1024 + 10)
    big = client.post(
        "/api/v1/locations/import/timeline",
        content=oversized,
        headers={"Content-Type": "application/json"},
    )
    assert big.status_code == 413


def test_browser_checkin_pending_grouping_counts_and_resolve_with_followup_and_recurrence(
    client, db_session
):
    areas = client.get("/api/v1/areas").json()
    lavoro_id = areas[1]["id"]
    proj = client.post(
        "/api/v1/projects", json={"name": "Appalti", "area_id": lavoro_id}
    ).json()
    goal = client.post(
        "/api/v1/goals",
        json={"title": "Chiudere bandi Q4", "level": "quarterly", "area_id": lavoro_id},
    ).json()

    place = _create_place(
        client,
        name="Comune di Torrenova",
        lat=38.0912,
        lng=14.6821,
        radius=150,
        area_id=lavoro_id,
    )

    # Two tasks at same saved place (one recurring!) + one ad-hoc task elsewhere
    t1 = _create_task(
        client,
        title="Deposito modulo A",
        place_id=place["id"],
        project_id=proj["id"],
        goal_id=goal["id"],
        due_date="2026-12-14",
        recurrence_rule={"frequency": "weekly", "interval": 1, "weekdays": [0]},
    )
    t2 = _create_task(
        client,
        title="Ritiro ricevuta B",
        place_id=place["id"],
        project_id=proj["id"],
    )
    t3 = _create_task(
        client,
        title="Task che completerò manualmente",
        place_id=place["id"],
    )
    _create_task(
        client,
        title="Consegna pacco Milano",
        location_name="Poste Milano",
        location_lat=45.4642,
        location_lng=9.1900,
        location_radius_meters=150,
    )

    # Browser check-in at Torrenova matches the 3 open tasks at that place immediately
    chk = client.post(
        "/api/v1/locations/checkin",
        json={"latitude": 38.0912, "longitude": 14.6821, "accuracy_meters": 200},
    )
    assert chk.status_code == 200
    chk_data = chk.json()
    assert chk_data["matched_count"] == 3
    assert chk_data["last_position"]["source"] == "browser_checkin"
    assert len(chk_data["pending_visits"]) == 3

    # Manually complete t3 -> GET /visits/pending excludes t3 & counts reflect 2 remaining
    client.post(f"/api/v1/tasks/{t3['id']}/complete")

    counts = client.get("/api/v1/tasks/counts").json()
    assert counts["pending_visits"] == 2

    pending = client.get("/api/v1/locations/visits/pending").json()
    assert pending["total_pending_tasks"] == 2
    assert len(pending["groups"]) == 1
    group = pending["groups"][0]
    assert group["place_id"] == place["id"]
    assert group["location_label"] == "Comune di Torrenova"
    assert len(group["visits"]) == 2

    visits_by_task = {v["task_id"]: v for v in group["visits"]}
    v1_id = visits_by_task[t1["id"]]["visit_id"]
    v2_id = visits_by_task[t2["id"]]["visit_id"]

    # Resolve t1: complete (must spawn next recurrence!) + create follow-up with keep_location=False
    res1 = client.post(
        f"/api/v1/locations/visits/{v1_id}/resolve",
        json={
            "action": "complete",
            "followup": {
                "title": "Controllare pubblicazione albo",
                "due_date": "2026-12-21",
                "status": "waiting_for",
                "priority": 2,
                "keep_location": False,
            },
        },
    )
    assert res1.status_code == 200
    r1_data = res1.json()
    assert r1_data["visit"]["status"] == "completed"
    assert r1_data["completed_task"]["status"] == "done"
    assert r1_data["followup_task"] is not None
    followup1 = r1_data["followup_task"]
    assert followup1["title"] == "Controllare pubblicazione albo"
    assert followup1["status"] == "waiting_for"
    assert followup1["priority"] == 2
    assert followup1["area_id"] == lavoro_id
    assert followup1["project_id"] == proj["id"]
    assert followup1["goal_id"] == goal["id"]
    assert followup1["place_id"] is None
    assert followup1["resolved_location"] is None
    assert r1_data["visit"]["followup_task_id"] == followup1["id"]

    # Check that recurrence spawned next occurrence of t1
    all_tasks = client.get("/api/v1/tasks?view=all").json()
    spawned = [t for t in all_tasks if t["recurrence_parent_id"] == t1["id"]]
    assert len(spawned) == 1
    assert spawned[0]["status"] == "active"
    assert spawned[0]["place_id"] == place["id"]

    # Resolve t2: complete + followup with keep_location=True
    res2 = client.post(
        f"/api/v1/locations/visits/{v2_id}/resolve",
        json={
            "action": "complete",
            "followup": {
                "title": "Ritirare timbro finale",
                "status": "active",
                "priority": 1,
                "keep_location": True,
            },
        },
    )
    assert res2.status_code == 200
    followup2 = res2.json()["followup_task"]
    assert followup2["place_id"] == place["id"]
    assert followup2["resolved_location"] is not None

    # Double-resolving returns 409
    dup = client.post(f"/api/v1/locations/visits/{v2_id}/resolve", json={"action": "dismiss"})
    assert dup.status_code == 409

    # Final pending visits count is 0
    assert client.get("/api/v1/locations/visits/pending").json()["total_pending_tasks"] == 0
    assert client.get("/api/v1/tasks/counts").json()["pending_visits"] == 0


def test_timeline_import_supports_multipart_and_grouping_sort_and_auth(client, monkeypatch):
    place_old = _create_place(client, name="Luogo Vecchio", lat=38.0912, lng=14.6821, radius=150)
    _create_task(client, title="Task vecchio", place_id=place_old["id"])
    _create_task(
        client,
        title="Task ad-hoc nuovo",
        location_name="Libreria Centro",
        location_lat=45.4642,
        location_lng=9.1900,
        location_radius_meters=150,
    )

    now = datetime.now(UTC)
    timeline_payload = {
        "semanticSegments": [
            {
                "startTime": (now - timedelta(hours=5)).isoformat(),
                "endTime": (now - timedelta(hours=4, minutes=45)).isoformat(),
                "visit": {"topCandidate": {"placeLocation": {"latLng": "38.0912°, 14.6821°"}}},
            },
            {
                "startTime": (now - timedelta(hours=1)).isoformat(),
                "endTime": (now - timedelta(minutes=40)).isoformat(),
                "visit": {"topCandidate": {"placeLocation": {"latLng": "45.4642°, 9.1900°"}}},
            },
        ]
    }
    boundary = "----TestBoundary12345"
    body = (
        f"--{boundary}\r\n"
        'Content-Disposition: form-data; name="file"; filename="Timeline.json"\r\n'
        "Content-Type: application/json\r\n\r\n"
        f"{json.dumps(timeline_payload)}\r\n"
        f"--{boundary}--\r\n"
    ).encode()

    imp = client.post(
        "/api/v1/locations/import/timeline?days=7",
        content=body,
        headers={"Content-Type": f"multipart/form-data; boundary={boundary}"},
    )
    assert imp.status_code == 200
    assert imp.json() == {"segments_scanned": 2, "visits_matched": 2, "pending_created": 2}

    pending = client.get("/api/v1/locations/visits/pending").json()
    assert pending["total_pending_tasks"] == 2
    assert len(pending["groups"]) == 2
    # Sorted newest first: Libreria Centro (-40m) before Luogo Vecchio (-4h45m)
    assert pending["groups"][0]["location_label"] == "Libreria Centro"
    assert pending["groups"][1]["location_label"] == "Luogo Vecchio"

    # Auth protection check on all authenticated endpoints
    from fastapi import HTTPException, status

    def _reject_unauthenticated(_req, _db):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing or invalid authorization header",
        )

    monkeypatch.setattr("app.core.extensions._auth_provider", _reject_unauthenticated)
    assert client.get("/api/v1/locations/settings").status_code == 401
    assert client.put("/api/v1/locations/settings", json={"enabled": True}).status_code == 401
    assert client.post("/api/v1/locations/settings/rotate-token").status_code == 401
    assert client.get("/api/v1/locations/visits/pending").status_code == 401
    assert (
        client.post(
            "/api/v1/locations/checkin",
            json={"latitude": 38.0, "longitude": 14.0},
        ).status_code
        == 401
    )
    assert (
        client.post(
            "/api/v1/locations/import/timeline",
            json={"semanticSegments": []},
        ).status_code
        == 401
    )


def test_location_visit_edge_cases_and_independent_task_cooldown(client, db_session):
    place = _create_place(client, name="Banca", lat=38.1000, lng=14.7000, radius=150)
    t_a = _create_task(client, title="Versamento A", place_id=place["id"])
    t_b = _create_task(client, title="Estratto B", place_id=place["id"])

    token = client.post("/api/v1/locations/settings/rotate-token").json()["webhook_token"]

    # Basic Auth with empty username ":<token>" succeeds; malformed base64 & invalid coords fail
    empty_user_basic = base64.b64encode(f":{token}".encode()).decode("ascii")
    assert (
        client.post(
            "/api/v1/locations/webhook/owntracks",
            json={"_type": "status"},
            headers={"Authorization": f"Basic {empty_user_basic}"},
        ).status_code
        == 200
    )
    assert (
        client.post(
            "/api/v1/locations/webhook/owntracks",
            json={"_type": "location", "lat": 38.1, "lon": 14.7},
            headers={"Authorization": "Basic not-valid-base64!!!"},
        ).status_code
        == 401
    )
    assert (
        client.post(
            "/api/v1/locations/webhook/owntracks",
            content=b"not-json",
            headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"},
        ).status_code
        == 400
    )
    assert (
        client.post(
            "/api/v1/locations/webhook/owntracks",
            json={"_type": "location", "lat": 95.0, "lon": 14.7},
            headers={"Authorization": f"Bearer {token}"},
        ).status_code
        == 422
    )

    # Timeline parser supports dict lat/lng variants and direct list payloads
    now = datetime.now(UTC)
    scanned, segs = parse_google_timeline_json(
        [
            {
                "startTime": (now - timedelta(hours=2)).isoformat(),
                "endTime": (now - timedelta(hours=1, minutes=50)).isoformat(),
                "visit": {
                    "topCandidate": {
                        "placeLocation": {"latitudeE7": 381000000, "longitudeE7": 147000000}
                    }
                },
            },
            {
                "startTime": (now - timedelta(hours=1)).isoformat(),
                "endTime": (now - timedelta(minutes=50)).isoformat(),
                "visit": {
                    "topCandidate": {
                        "placeLocation": {"latitude": 38.1000, "longitude": 14.7000}
                    }
                },
            },
        ],
        days=7,
        now=now,
    )
    assert scanned == 2
    assert len(segs) == 2

    # Trigger visits for both t_a and t_b via check-in
    client.post("/api/v1/locations/checkin", json={"latitude": 38.1000, "longitude": 14.7000})
    pending = client.get("/api/v1/locations/visits/pending").json()
    by_task = {v["task_id"]: v["visit_id"] for v in pending["groups"][0]["visits"]}
    assert set(by_task.keys()) == {t_a["id"], t_b["id"]}

    # Resolve t_a as not_yet (rejected if followup passed!) and t_b as dismiss
    bad_resolve = client.post(
        f"/api/v1/locations/visits/{by_task[t_a['id']]}/resolve",
        json={"action": "not_yet", "followup": {"title": "Should fail"}},
    )
    assert bad_resolve.status_code == 422
    assert (
        client.post(
            f"/api/v1/locations/visits/{uuid.uuid4()}/resolve",
            json={"action": "dismiss"},
        ).status_code
        == 404
    )

    assert (
        client.post(
            f"/api/v1/locations/visits/{by_task[t_a['id']]}/resolve",
            json={"action": "not_yet"},
        ).status_code
        == 200
    )
    assert (
        client.post(
            f"/api/v1/locations/visits/{by_task[t_b['id']]}/resolve",
            json={"action": "dismiss"},
        ).status_code
        == 200
    )

    # Re-checkin immediately: t_a is suppressed by cooldown, t_b (dismissed) triggers again!
    chk2 = client.post(
        "/api/v1/locations/checkin", json={"latitude": 38.1000, "longitude": 14.7000}
    ).json()
    assert chk2["matched_count"] == 1
    assert chk2["pending_visits"][0]["task_id"] == t_b["id"]

    # Archiving t_b manually auto-dismisses its pending visit on GET /visits/pending
    client.patch(f"/api/v1/tasks/{t_b['id']}", json={"status": "archived"})
    pending_final = client.get("/api/v1/locations/visits/pending").json()
    assert pending_final["total_pending_tasks"] == 0
    assert pending_final["groups"] == []


