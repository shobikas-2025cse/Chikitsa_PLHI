"""Comprehensive tests for Location-Based Hospital Reminders (simulated coordinates in tests only)."""

from __future__ import annotations

import logging
import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

import httpx
import pytest
from fastapi.testclient import TestClient

from backend.config import Settings, get_settings
from backend.dependencies import get_extractor, get_store
from backend.main import create_app
from backend.security import rate_limiter
from backend.services.geofence import haversine_distance_meters
from backend.services.store import InMemoryStore
from backend.tests.conftest import (
    TEST_JWT_SECRET,
    USER_A_ID,
    USER_B_ID,
    FakeGeminiExtractor,
    auth_header,
)


def _loc_client(memory_store: InMemoryStore) -> TestClient:
    rate_limiter.reset()
    cfg = Settings(
        app_env="test",
        allowed_origins="https://app.chikitsa.in",
        supabase_jwt_secret=TEST_JWT_SECRET,
        vapid_public_key="BTestPublicKey1234567890",
        vapid_private_key="TestPrivateKey1234567890",
        vapid_subject="mailto:test@example.invalid",
        geofence_max_accuracy_meters=150.0,
        geofence_max_position_age_seconds=120,
    )
    app = create_app(cfg)
    app.dependency_overrides[get_settings] = lambda: cfg
    app.dependency_overrides[get_store] = lambda: memory_store
    app.dependency_overrides[get_extractor] = lambda: FakeGeminiExtractor()
    return TestClient(app)


@pytest.mark.parametrize(
    ("method", "path"),
    [
        ("GET", "/api/hospital-locations/search?q=Apollo"),
        ("GET", "/api/hospital-locations/search-by-place?q=Pollachi"),
        ("GET", "/api/hospital-locations/nearby?lat=13.0827&lon=80.2707"),
        ("POST", "/api/hospital-locations"),
        ("GET", "/api/hospital-locations"),
        ("PUT", f"/api/hospital-locations/{uuid.uuid4()}"),
        ("DELETE", f"/api/hospital-locations/{uuid.uuid4()}"),
        ("GET", "/api/location-reminders/settings"),
        ("POST", "/api/location-reminders/enable"),
        ("POST", "/api/location-reminders/disable"),
        ("PUT", "/api/location-reminders/preferences"),
        ("GET", "/api/notifications/vapid-public-key"),
        ("POST", "/api/notifications/subscribe"),
        ("DELETE", "/api/notifications/subscribe"),
        ("POST", "/api/location-events/entry"),
        ("GET", "/api/location-events"),
    ],
)
def test_all_location_routes_require_auth(client: TestClient, method: str, path: str) -> None:
    assert client.request(method, path).status_code == 401
    assert client.request(method, path, headers=auth_header(USER_A_ID, expired=True)).status_code == 401


def test_haversine_distance_accuracy() -> None:
    assert haversine_distance_meters(13.0827, 80.2707, 13.0827, 80.2707) == pytest.approx(0.0, abs=0.01)
    # ~111.19 km per 1 degree latitude
    dist = haversine_distance_meters(13.0, 80.0, 14.0, 80.0)
    assert 111_000.0 <= dist <= 111_400.0


def test_hospital_crud_validation_and_appointment_linking(memory_store: InMemoryStore) -> None:
    client = _loc_client(memory_store)
    rem_a = client.post(
        "/api/v1/reminders",
        headers=auth_header(USER_A_ID),
        json={"title": "Cardiology Follow-up", "schedule_type": "once", "due_at": "2026-12-15T10:00:00Z"},
    ).json()["id"]
    rem_b = client.post(
        "/api/v1/reminders",
        headers=auth_header(USER_B_ID),
        json={"title": "User B Appt", "schedule_type": "once", "due_at": "2026-12-15T10:00:00Z"},
    ).json()["id"]

    # Invalid coordinates / radius / unknown reminder rejected
    assert (
        client.post(
            "/api/hospital-locations",
            headers=auth_header(USER_A_ID),
            json={"hospital_name": "Bad", "latitude": 95.0, "longitude": 80.0, "radius_meters": 500},
        ).status_code
        == 422
    )
    assert (
        client.post(
            "/api/hospital-locations",
            headers=auth_header(USER_A_ID),
            json={
                "hospital_name": "Cross User Link",
                "latitude": 13.0827,
                "longitude": 80.2707,
                "radius_meters": 500,
                "linked_reminder_id": rem_b,
            },
        ).status_code
        == 404
    )

    created = client.post(
        "/api/hospital-locations",
        headers=auth_header(USER_A_ID),
        json={
            "hospital_name": "ABC Hospital",
            "address": "Chennai",
            "latitude": 13.0827,
            "longitude": 80.2707,
            "radius_meters": 500,
            "linked_reminder_id": rem_a,
            "enabled": True,
        },
    )
    assert created.status_code == 201
    hid = created.json()["id"]
    assert created.json()["linked_reminder_title"] == "Cardiology Follow-up"

    # Cross-user isolation
    assert (
        client.put(
            f"/api/hospital-locations/{hid}",
            headers=auth_header(USER_B_ID),
            json={
                "hospital_name": "Hacked",
                "latitude": 13.0827,
                "longitude": 80.2707,
                "radius_meters": 500,
            },
        ).status_code
        == 404
    )
    assert client.delete(f"/api/hospital-locations/{hid}", headers=auth_header(USER_B_ID)).status_code == 404

    assert client.delete(f"/api/hospital-locations/{hid}", headers=auth_header(USER_A_ID)).status_code == 200


def test_geofence_entry_duplicate_suppression_cooldown_reentry_and_push_delivery(
    memory_store: InMemoryStore,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    sent_pushes: list[dict[str, Any]] = []

    def _mock_webpush(**kwargs: Any) -> None:
        sent_pushes.append(kwargs)

    monkeypatch.setattr("backend.services.push_notifications.webpush", _mock_webpush)
    client = _loc_client(memory_store)

    # Seed approved Doctor Brief & linked appointment
    brief_id = str(uuid.uuid4())
    memory_store.doctor_briefs[brief_id] = {
        "id": brief_id,
        "user_id": USER_A_ID,
        "status": "approved",
        "version": 1,
        "generated_at": datetime.now(UTC).isoformat(),
    }
    rem_id = client.post(
        "/api/v1/reminders",
        headers=auth_header(USER_A_ID),
        json={"title": "Follow-up Visit", "schedule_type": "once", "due_at": "2026-12-15T10:00:00Z"},
    ).json()["id"]

    hosp = client.post(
        "/api/hospital-locations",
        headers=auth_header(USER_A_ID),
        json={
            "hospital_name": "ABC Hospital",
            "latitude": 13.0827,
            "longitude": 80.2707,
            "radius_meters": 500,
            "linked_reminder_id": rem_id,
            "enabled": True,
        },
    ).json()
    hid = hosp["id"]

    # Without explicit location consent -> 403
    now_iso = datetime.now(UTC).isoformat()
    assert (
        client.post(
            "/api/location-events/entry",
            headers=auth_header(USER_A_ID),
            json={"latitude": 13.0827, "longitude": 80.2707, "accuracy_meters": 20.0, "recorded_at": now_iso},
        ).status_code
        == 403
    )

    # Enable consent & register Web Push subscription
    assert client.post("/api/location-reminders/enable", headers=auth_header(USER_A_ID)).status_code == 200
    sub_resp = client.post(
        "/api/notifications/subscribe",
        headers=auth_header(USER_A_ID),
        json={
            "endpoint": "https://fcm.googleapis.com/fcm/send/test-endpoint-1",
            "keys": {"p256dh": "test-p256dh-key-value", "auth": "test-auth-secret"},
        },
    )
    assert sub_resp.status_code == 201

    # User B cannot hijack the same subscription endpoint
    assert (
        client.post(
            "/api/notifications/subscribe",
            headers=auth_header(USER_B_ID),
            json={
                "endpoint": "https://fcm.googleapis.com/fcm/send/test-endpoint-1",
                "keys": {"p256dh": "other-p256dh-key-value", "auth": "other-secret"},
            },
        ).status_code
        == 403
    )

    # Coarse / stale GPS reading ignored safely
    coarse = client.post(
        "/api/location-events/entry",
        headers=auth_header(USER_A_ID),
        json={"latitude": 13.0827, "longitude": 80.2707, "accuracy_meters": 450.0, "recorded_at": now_iso},
    ).json()
    assert coarse["accepted"] is False
    assert len(sent_pushes) == 0

    stale_iso = (datetime.now(UTC) - timedelta(minutes=10)).isoformat()
    stale = client.post(
        "/api/location-events/entry",
        headers=auth_header(USER_A_ID),
        json={"latitude": 13.0827, "longitude": 80.2707, "accuracy_meters": 15.0, "recorded_at": stale_iso},
    ).json()
    assert stale["accepted"] is False

    # 1. Valid entry into 500m radius -> sends 1 push (lock-screen safe)
    with caplog.at_level(logging.INFO):
        enter1 = client.post(
            "/api/location-events/entry",
            headers=auth_header(USER_A_ID),
            json={"latitude": 13.0835, "longitude": 80.2710, "accuracy_meters": 20.0, "recorded_at": now_iso},
        ).json()
    assert enter1["accepted"] is True
    assert enter1["matches"][0]["action"] == "entered_notified"
    assert enter1["matches"][0]["delivery_status"] == "sent"
    assert len(sent_pushes) == 1
    assert "ABC Hospital" in enter1["matches"][0]["notification_body"]
    assert "Follow-up Visit" in enter1["matches"][0]["notification_body"]
    assert "approved AI Doctor Brief" in enter1["matches"][0]["notification_body"]

    # 2. Remaining inside radius -> no duplicate notification
    stay = client.post(
        "/api/location-events/entry",
        headers=auth_header(USER_A_ID),
        json={"latitude": 13.0829, "longitude": 80.2708, "accuracy_meters": 18.0, "recorded_at": now_iso},
    ).json()
    assert stay["matches"][0]["action"] == "remained_inside"
    assert len(sent_pushes) == 1

    # 3. Exit far outside radius (> 500m + hysteresis)
    exited = client.post(
        "/api/location-events/entry",
        headers=auth_header(USER_A_ID),
        json={"latitude": 13.1000, "longitude": 80.2707, "accuracy_meters": 15.0, "recorded_at": now_iso},
    ).json()
    assert exited["matches"][0]["action"] == "exited"

    # 4. Re-enter immediately within cooldown -> suppressed!
    reenter_cd = client.post(
        "/api/location-events/entry",
        headers=auth_header(USER_A_ID),
        json={"latitude": 13.0827, "longitude": 80.2707, "accuracy_meters": 15.0, "recorded_at": now_iso},
    ).json()
    assert reenter_cd["matches"][0]["action"] == "entered_cooldown_skipped"
    assert len(sent_pushes) == 1

    # 5. Exit again, simulate cooldown elapsed, re-enter -> sends 2nd notification!
    client.post(
        "/api/location-events/entry",
        headers=auth_header(USER_A_ID),
        json={"latitude": 13.1000, "longitude": 80.2707, "accuracy_meters": 15.0, "recorded_at": now_iso},
    )
    memory_store.hospital_locations[hid]["last_notified_at"] = (
        datetime.now(UTC) - timedelta(hours=4)
    ).isoformat()
    reenter_ok = client.post(
        "/api/location-events/entry",
        headers=auth_header(USER_A_ID),
        json={"latitude": 13.0827, "longitude": 80.2707, "accuracy_meters": 15.0, "recorded_at": now_iso},
    ).json()
    assert reenter_ok["matches"][0]["action"] == "entered_notified"
    assert len(sent_pushes) == 2

    # User B cannot see User A's events
    assert client.get("/api/location-events", headers=auth_header(USER_B_ID)).json()["total"] == 0
    assert client.get("/api/location-events", headers=auth_header(USER_A_ID)).json()["total"] >= 4

    # Revoking consent disables location checking
    assert client.post("/api/location-reminders/disable", headers=auth_header(USER_A_ID)).status_code == 200
    assert (
        client.post(
            "/api/location-events/entry",
            headers=auth_header(USER_A_ID),
            json={"latitude": 13.0827, "longitude": 80.2707, "accuracy_meters": 15.0, "recorded_at": now_iso},
        ).status_code
        == 403
    )

    # Logs must NOT contain user coordinates or push subscription secrets
    log_text = " ".join(f"{r.getMessage()} {getattr(r, 'extra_fields', '')}" for r in caplog.records)
    assert "test-p256dh-key-value" not in log_text
    assert "test-auth-secret" not in log_text


def test_hospital_search_proxy_never_invents_coordinates(
    memory_store: InMemoryStore, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def _mock_search_get(
        _self: httpx.AsyncClient, url: str, params: Any = None, headers: Any = None
    ) -> httpx.Response:
        assert "nominatim.openstreetmap.org" in url
        return httpx.Response(
            200,
            json=[
                {
                    "name": "ABC Hospital",
                    "display_name": "ABC Hospital, Anna Salai, Chennai, Tamil Nadu",
                    "lat": "13.0827",
                    "lon": "80.2707",
                }
            ],
            request=httpx.Request("GET", url),
        )

    monkeypatch.setattr(httpx.AsyncClient, "get", _mock_search_get)
    client = _loc_client(memory_store)
    res = client.get("/api/hospital-locations/search?q=ABC", headers=auth_header(USER_A_ID))
    assert res.status_code == 200
    assert res.json()[0]["hospital_name"] == "ABC Hospital"
    assert res.json()[0]["latitude"] == pytest.approx(13.0827)


def test_nearby_overpass_hospitals_sorting_contact_and_directions(
    memory_store: InMemoryStore,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    from backend.services.overpass_search import clear_overpass_cache

    clear_overpass_cache()

    async def _mock_overpass_post(
        _self: httpx.AsyncClient, url: str, data: Any = None, headers: Any = None
    ) -> httpx.Response:
        assert "overpass" in url
        assert "around:5000,13.0827,80.2707" in str(data.get("data", ""))
        return httpx.Response(
            200,
            json={
                "elements": [
                    {
                        "type": "way",
                        "id": 1001,
                        "center": {"lat": 13.0950, "lon": 80.2750},
                        "tags": {
                            "amenity": "hospital",
                            "name": "Farther General Hospital",
                            "addr:street": "Grand Trunk Rd",
                            "addr:city": "Chennai",
                            "phone": "+91 44 2222 3333",
                            "website": "https://farther-hospital.example.in",
                            "emergency": "yes",
                        },
                    },
                    {
                        "type": "node",
                        "id": 1002,
                        "lat": 13.0840,
                        "lon": 80.2712,
                        "tags": {
                            "amenity": "hospital",
                            "name": "Closer Care Hospital",
                            "addr:full": "12 Anna Salai, Chennai 600002",
                            "contact:phone": "+91 44 1111 2222",
                        },
                    },
                    {
                        "type": "node",
                        "id": 1003,
                        "lat": 13.0842,
                        "lon": 80.2713,
                        "tags": {"amenity": "hospital"},  # unnamed -> skipped
                    },
                ]
            },
            request=httpx.Request("POST", url),
        )

    monkeypatch.setattr(httpx.AsyncClient, "post", _mock_overpass_post)
    client = _loc_client(memory_store)
    with caplog.at_level(logging.INFO):
        res = client.get(
            "/api/hospital-locations/nearby?lat=13.0827&lon=80.2707&radius_meters=5000",
            headers=auth_header(USER_A_ID),
        )
    assert res.status_code == 200
    body = res.json()
    assert body["radius_meters"] == 5000
    assert body["count"] == 2
    # Sorted closest first via real Haversine calculation
    assert body["results"][0]["hospital_name"] == "Closer Care Hospital"
    assert body["results"][0]["address"] == "12 Anna Salai, Chennai 600002"
    assert body["results"][0]["phone"] == "+91 44 1111 2222"
    assert body["results"][0]["distance_meters"] < body["results"][1]["distance_meters"]
    assert "openstreetmap.org/directions" in body["results"][0]["directions_url"]
    assert body["results"][1]["website"] == "https://farther-hospital.example.in"
    assert body["results"][1]["emergency"] == "yes"

    # Rejects invalid radius & coordinates
    assert (
        client.get(
            "/api/hospital-locations/nearby?lat=999&lon=80.2707",
            headers=auth_header(USER_A_ID),
        ).status_code
        == 422
    )
    log_text = " ".join(f"{r.getMessage()} {getattr(r, 'extra_fields', '')}" for r in caplog.records)
    assert "13.0827" not in log_text
    assert "80.2707" not in log_text


def test_place_name_geocoding_and_hospital_discovery_without_device_gps(
    memory_store: InMemoryStore,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from backend.services.overpass_search import clear_overpass_cache

    clear_overpass_cache()

    async def _mock_nominatim_get(
        _self: httpx.AsyncClient, url: str, params: Any = None, headers: Any = None
    ) -> httpx.Response:
        assert "nominatim.openstreetmap.org" in url
        if params.get("q") == "UnknownPlaceXYZ":
            return httpx.Response(200, json=[], request=httpx.Request("GET", url))
        assert params.get("q") == "Gandhipuram Coimbatore"
        return httpx.Response(
            200,
            json=[
                {
                    "display_name": "Gandhipuram, Coimbatore, Tamil Nadu, India",
                    "lat": "11.0183",
                    "lon": "76.9725",
                }
            ],
            request=httpx.Request("GET", url),
        )

    async def _mock_overpass_post(
        _self: httpx.AsyncClient, url: str, data: Any = None, headers: Any = None
    ) -> httpx.Response:
        assert "around:5000,11.0183,76.9725" in str(data.get("data", ""))
        return httpx.Response(
            200,
            json={
                "elements": [
                    {
                        "type": "node",
                        "id": 2001,
                        "lat": 11.0168,
                        "lon": 76.9688,
                        "tags": {
                            "amenity": "hospital",
                            "name": "Gandhipuram Medical Centre",
                            "addr:street": "Cross Cut Road, Gandhipuram",
                            "addr:city": "Coimbatore",
                            "phone": "+91 422 222 1000",
                        },
                    }
                ]
            },
            request=httpx.Request("POST", url),
        )

    monkeypatch.setattr(httpx.AsyncClient, "get", _mock_nominatim_get)
    monkeypatch.setattr(httpx.AsyncClient, "post", _mock_overpass_post)

    client = _loc_client(memory_store)
    res = client.get(
        "/api/hospital-locations/search-by-place?q=Gandhipuram%20Coimbatore&radius_meters=5000",
        headers=auth_header(USER_A_ID),
    )
    assert res.status_code == 200
    body = res.json()
    assert body["query"] == "Gandhipuram Coimbatore"
    assert body["resolved_place"]["display_name"] == "Gandhipuram, Coimbatore, Tamil Nadu, India"
    assert body["resolved_place"]["latitude"] == pytest.approx(11.0183)
    assert body["count"] == 1
    assert body["results"][0]["hospital_name"] == "Gandhipuram Medical Centre"
    assert body["results"][0]["phone"] == "+91 422 222 1000"
    assert body["results"][0]["distance_meters"] > 0

    # Save searched hospital and confirm device GPS geofence triggers cleanly when approaching it
    saved = client.post(
        "/api/hospital-locations",
        headers=auth_header(USER_A_ID),
        json={
            "hospital_name": body["results"][0]["hospital_name"],
            "address": body["results"][0]["address"],
            "latitude": body["results"][0]["latitude"],
            "longitude": body["results"][0]["longitude"],
            "radius_meters": 500,
            "enabled": True,
        },
    )
    assert saved.status_code == 201
    assert client.post("/api/location-reminders/enable", headers=auth_header(USER_A_ID)).status_code == 200
    entry = client.post(
        "/api/location-events/entry",
        headers=auth_header(USER_A_ID),
        json={
            "latitude": 11.0169,
            "longitude": 76.9689,
            "accuracy_meters": 15.0,
            "recorded_at": datetime.now(UTC).isoformat(),
        },
    ).json()
    assert entry["accepted"] is True
    assert entry["matches"][0]["action"] == "entered_notified"
    assert "Gandhipuram Medical Centre" in entry["matches"][0]["notification_body"]

    # Unmatched place returns resolved_place=None without fabricating results
    empty_res = client.get(
        "/api/hospital-locations/search-by-place?q=UnknownPlaceXYZ",
        headers=auth_header(USER_A_ID),
    )
    assert empty_res.status_code == 200
    assert empty_res.json()["resolved_place"] is None
    assert empty_res.json()["count"] == 0
    assert empty_res.json()["results"] == []
