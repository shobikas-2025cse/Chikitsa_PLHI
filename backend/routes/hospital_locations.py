"""FastAPI routes for Location-Based Hospital Reminders, Geofencing, and Web Push."""

from __future__ import annotations

import logging
from datetime import UTC, datetime
from uuid import UUID

import httpx
from fastapi import APIRouter, Depends, HTTPException, Query, Request, status

from backend.config import Settings, get_settings
from backend.dependencies import get_store
from backend.schemas.common import PaginatedResponse
from backend.schemas.hospital_locations import (
    GeofenceEvaluationMatch,
    HospitalLocationCreateRequest,
    HospitalLocationResponse,
    HospitalLocationUpdateRequest,
    HospitalSearchResult,
    LocationNotificationEventResponse,
    LocationPositionCheckRequest,
    LocationPositionCheckResponse,
    LocationPreferencesUpdateRequest,
    LocationReminderSettingsResponse,
    NearbyHospitalSearchResponse,
    NearbyHospitalSearchResult,
    PlaceHospitalSearchResponse,
    PushSubscriptionCreateRequest,
    PushSubscriptionDeleteRequest,
    ResolvedPlace,
)
from backend.security import AuthenticatedUser, get_current_user, rate_limiter
from backend.services.audit import record_audit_event
from backend.services.geofence import (
    evaluate_geofence_transition,
    haversine_distance_meters,
    is_reading_reliable,
)
from backend.services.overpass_search import (
    fetch_nearby_hospitals_overpass,
    geocode_place_nominatim,
)
from backend.services.push_notifications import (
    build_hospital_notification_content,
    deliver_web_push_to_subscriptions,
)
from backend.services.store import DataStore

logger = logging.getLogger(__name__)

hospitals_router = APIRouter(prefix="/api/hospital-locations", tags=["hospital-locations"])
settings_router = APIRouter(prefix="/api/location-reminders", tags=["location-reminders"])
notifications_router = APIRouter(prefix="/api/notifications", tags=["notifications"])
events_router = APIRouter(prefix="/api/location-events", tags=["location-events"])


@hospitals_router.get("/search", response_model=list[HospitalSearchResult])
async def search_hospitals(
    q: str = Query(min_length=2, max_length=120),
    current_user: AuthenticatedUser = Depends(get_current_user),
    settings: Settings = Depends(get_settings),
) -> list[HospitalSearchResult]:
    """Search real hospitals via OpenStreetMap Nominatim (never fabricates coordinates)."""
    rate_limiter.check(f"hospital_search:{current_user.user_id}", limit=settings.rate_limit_api_per_minute, window_seconds=60)
    query_text = q.strip()
    if "hospital" not in query_text.lower() and "clinic" not in query_text.lower():
        search_q = f"{query_text} hospital"
    else:
        search_q = query_text

    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            resp = await client.get(
                "https://nominatim.openstreetmap.org/search",
                params={"q": search_q, "format": "jsonv2", "limit": "8", "addressdetails": "1"},
                headers={"User-Agent": "Chikitsa-PLHI/1.0 (https://chikitsa.in)"},
            )
        resp.raise_for_status()
        raw_items = resp.json()
    except httpx.HTTPError as exc:
        logger.warning("Hospital search upstream error", extra={"extra_fields": {"error_class": type(exc).__name__}})
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Hospital search service is temporarily unavailable. You can enter coordinates or pick on the map.",
        ) from exc

    results: list[HospitalSearchResult] = []
    for item in raw_items if isinstance(raw_items, list) else []:
        try:
            lat = float(item["lat"])
            lon = float(item["lon"])
        except (KeyError, TypeError, ValueError):
            continue
        display = str(item.get("display_name", "")).strip()
        name = str(item.get("name") or display.split(",")[0]).strip()[:160]
        if name:
            results.append(
                HospitalSearchResult(
                    display_name=display,
                    hospital_name=name,
                    address=display[:500],
                    latitude=lat,
                    longitude=lon,
                )
            )
    return results


@hospitals_router.get("/nearby", response_model=NearbyHospitalSearchResponse)
async def find_nearby_hospitals(
    lat: float = Query(ge=-90.0, le=90.0),
    lon: float = Query(ge=-180.0, le=180.0),
    radius_meters: int = Query(default=5000, ge=500, le=25000),
    current_user: AuthenticatedUser = Depends(get_current_user),
    settings: Settings = Depends(get_settings),
) -> NearbyHospitalSearchResponse:
    """Find real hospitals near current coordinates via OpenStreetMap Overpass API without storing GPS."""
    rate_limiter.check(
        f"hospital_nearby:{current_user.user_id}",
        limit=settings.rate_limit_api_per_minute,
        window_seconds=60,
    )
    try:
        items = await fetch_nearby_hospitals_overpass(
            latitude=lat,
            longitude=lon,
            radius_meters=radius_meters,
            overpass_url=settings.overpass_api_url,
            cache_ttl_seconds=settings.overpass_cache_ttl_seconds,
        )
    except httpx.HTTPError as exc:
        logger.warning(
            "Nearby hospital Overpass upstream error",
            extra={"extra_fields": {"error_class": type(exc).__name__}},
        )
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Nearby hospital lookup via OpenStreetMap Overpass is temporarily unavailable. You can still search by name or pick on the map.",
        ) from exc

    typed_results = [NearbyHospitalSearchResult(**item) for item in items]
    return NearbyHospitalSearchResponse(
        radius_meters=radius_meters,
        count=len(typed_results),
        results=typed_results,
    )


@hospitals_router.get("/search-by-place", response_model=PlaceHospitalSearchResponse)
async def search_hospitals_by_place(
    q: str = Query(min_length=2, max_length=160),
    radius_meters: int = Query(default=5000, ge=500, le=25000),
    current_user: AuthenticatedUser = Depends(get_current_user),
    settings: Settings = Depends(get_settings),
) -> PlaceHospitalSearchResponse:
    """Geocode any place/area/city/PIN code via Nominatim and search real Overpass hospitals around it."""
    rate_limiter.check(
        f"hospital_place_search:{current_user.user_id}",
        limit=settings.rate_limit_api_per_minute,
        window_seconds=60,
    )
    query_text = " ".join(q.strip().split())
    try:
        resolved = await geocode_place_nominatim(query=query_text)
    except httpx.HTTPError as exc:
        logger.warning(
            "Place geocoding upstream error",
            extra={"extra_fields": {"error_class": type(exc).__name__}},
        )
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Place geocoding service is temporarily unavailable. You can enter coordinates or pick on the map.",
        ) from exc

    if resolved is None:
        return PlaceHospitalSearchResponse(
            query=query_text,
            radius_meters=radius_meters,
            resolved_place=None,
            count=0,
            results=[],
        )

    try:
        items = await fetch_nearby_hospitals_overpass(
            latitude=resolved["latitude"],
            longitude=resolved["longitude"],
            radius_meters=radius_meters,
            overpass_url=settings.overpass_api_url,
            cache_ttl_seconds=settings.overpass_cache_ttl_seconds,
        )
    except httpx.HTTPError as exc:
        logger.warning(
            "Overpass lookup for geocoded place failed",
            extra={"extra_fields": {"error_class": type(exc).__name__}},
        )
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Hospital search around the selected area is temporarily unavailable. Please try again or pick on the map.",
        ) from exc

    typed_results = [NearbyHospitalSearchResult(**item) for item in items]
    return PlaceHospitalSearchResponse(
        query=query_text,
        radius_meters=radius_meters,
        resolved_place=ResolvedPlace(**resolved),
        count=len(typed_results),
        results=typed_results,
    )


@hospitals_router.post("", response_model=HospitalLocationResponse, status_code=status.HTTP_201_CREATED)
async def create_hospital_location(
    body: HospitalLocationCreateRequest,
    current_user: AuthenticatedUser = Depends(get_current_user),
    store: DataStore = Depends(get_store),
) -> HospitalLocationResponse:
    """Save a hospital location and geofence radius owned strictly by the authenticated user."""
    if body.linked_reminder_id is not None:
        title = await store.verify_reminder_belongs_to_user(
            current_user.user_id, str(body.linked_reminder_id)
        )
        if title is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Linked appointment reminder was not found.",
            )

    row = await store.create_hospital_location(
        current_user.user_id,
        {
            "hospital_name": body.hospital_name,
            "address": body.address,
            "latitude": body.latitude,
            "longitude": body.longitude,
            "radius_meters": body.radius_meters,
            "linked_reminder_id": str(body.linked_reminder_id) if body.linked_reminder_id else None,
            "enabled": body.enabled,
        },
    )
    await record_audit_event(
        store,
        user_id=current_user.user_id,
        action="hospital_location.create",
        resource_type="hospital_location",
        resource_id=row["id"],
        metadata={"radius_meters": body.radius_meters},
    )
    return HospitalLocationResponse(**row)


@hospitals_router.get("", response_model=list[HospitalLocationResponse])
async def list_hospital_locations(
    current_user: AuthenticatedUser = Depends(get_current_user),
    store: DataStore = Depends(get_store),
) -> list[HospitalLocationResponse]:
    """List saved hospital geofence locations for the authenticated user."""
    rows = await store.list_hospital_locations(current_user.user_id)
    return [HospitalLocationResponse(**r) for r in rows]


@hospitals_router.put("/{location_id}", response_model=HospitalLocationResponse)
async def update_hospital_location(
    location_id: UUID,
    body: HospitalLocationUpdateRequest,
    current_user: AuthenticatedUser = Depends(get_current_user),
    store: DataStore = Depends(get_store),
) -> HospitalLocationResponse:
    """Update saved hospital coordinates, radius, reminder link, or enabled state."""
    if body.linked_reminder_id is not None:
        title = await store.verify_reminder_belongs_to_user(
            current_user.user_id, str(body.linked_reminder_id)
        )
        if title is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Linked appointment reminder was not found.",
            )

    row = await store.update_hospital_location(
        current_user.user_id,
        str(location_id),
        {
            "hospital_name": body.hospital_name,
            "address": body.address,
            "latitude": body.latitude,
            "longitude": body.longitude,
            "radius_meters": body.radius_meters,
            "linked_reminder_id": str(body.linked_reminder_id) if body.linked_reminder_id else None,
            "enabled": body.enabled,
        },
    )
    if not row:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Hospital location not found.")
    return HospitalLocationResponse(**row)


@hospitals_router.delete("/{location_id}")
async def delete_hospital_location(
    location_id: UUID,
    current_user: AuthenticatedUser = Depends(get_current_user),
    store: DataStore = Depends(get_store),
) -> dict[str, bool]:
    """Delete a saved hospital location."""
    deleted = await store.delete_hospital_location(current_user.user_id, str(location_id))
    if not deleted:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Hospital location not found.")
    await record_audit_event(
        store,
        user_id=current_user.user_id,
        action="hospital_location.delete",
        resource_type="hospital_location",
        resource_id=str(location_id),
    )
    return {"deleted": True}


@settings_router.get("/settings", response_model=LocationReminderSettingsResponse)
async def get_location_settings(
    current_user: AuthenticatedUser = Depends(get_current_user),
    store: DataStore = Depends(get_store),
) -> LocationReminderSettingsResponse:
    row = await store.get_location_settings(current_user.user_id)
    return LocationReminderSettingsResponse(**row)


@settings_router.post("/enable", response_model=LocationReminderSettingsResponse)
async def enable_location_reminders(
    current_user: AuthenticatedUser = Depends(get_current_user),
    store: DataStore = Depends(get_store),
) -> LocationReminderSettingsResponse:
    """Explicitly grant consent to use device location for hospital proximity reminders."""
    now = datetime.now(UTC).isoformat()
    row = await store.upsert_location_settings(
        current_user.user_id,
        {"location_reminders_enabled": True, "consent_granted_at": now, "consent_revoked_at": None},
    )
    await record_audit_event(
        store,
        user_id=current_user.user_id,
        action="location_reminders.enable",
        resource_type="location_reminder_settings",
        resource_id=current_user.user_id,
    )
    return LocationReminderSettingsResponse(**row)


@settings_router.post("/disable", response_model=LocationReminderSettingsResponse)
async def disable_location_reminders(
    current_user: AuthenticatedUser = Depends(get_current_user),
    store: DataStore = Depends(get_store),
) -> LocationReminderSettingsResponse:
    """Disable location reminders and record consent revocation."""
    now = datetime.now(UTC).isoformat()
    row = await store.upsert_location_settings(
        current_user.user_id,
        {"location_reminders_enabled": False, "consent_revoked_at": now},
    )
    await record_audit_event(
        store,
        user_id=current_user.user_id,
        action="location_reminders.disable",
        resource_type="location_reminder_settings",
        resource_id=current_user.user_id,
    )
    return LocationReminderSettingsResponse(**row)


@settings_router.put("/preferences", response_model=LocationReminderSettingsResponse)
async def update_location_preferences(
    body: LocationPreferencesUpdateRequest,
    current_user: AuthenticatedUser = Depends(get_current_user),
    store: DataStore = Depends(get_store),
) -> LocationReminderSettingsResponse:
    row = await store.upsert_location_settings(
        current_user.user_id,
        {
            "cooldown_minutes": body.cooldown_minutes,
            "notify_on_arrival": body.notify_on_arrival,
            "notify_doctor_brief": body.notify_doctor_brief,
            "notify_upcoming_appointment": body.notify_upcoming_appointment,
        },
    )
    return LocationReminderSettingsResponse(**row)


@notifications_router.get("/vapid-public-key")
async def get_vapid_public_key(
    _current_user: AuthenticatedUser = Depends(get_current_user),
    settings: Settings = Depends(get_settings),
) -> dict[str, str | bool]:
    """Return only the public VAPID key (private key stays strictly on the backend)."""
    return {
        "configured": bool(settings.vapid_public_key.strip()),
        "public_key": settings.vapid_public_key.strip(),
    }


@notifications_router.post("/subscribe", status_code=status.HTTP_201_CREATED)
async def subscribe_push(
    body: PushSubscriptionCreateRequest,
    request: Request,
    current_user: AuthenticatedUser = Depends(get_current_user),
    store: DataStore = Depends(get_store),
) -> dict[str, str | bool]:
    """Register an authenticated Web Push (or future mobile push) subscription."""
    row = await store.upsert_push_subscription(
        current_user.user_id,
        {
            "endpoint": body.endpoint,
            "p256dh": body.keys.p256dh,
            "auth_secret": body.keys.auth,
            "platform": body.platform,
            "user_agent": (request.headers.get("user-agent") or "")[:240] or None,
        },
    )
    await record_audit_event(
        store,
        user_id=current_user.user_id,
        action="notifications.subscribe",
        resource_type="push_subscription",
        resource_id=row["id"],
        metadata={"platform": body.platform},
    )
    return {"id": row["id"], "active": True}


@notifications_router.delete("/subscribe")
async def unsubscribe_push(
    body: PushSubscriptionDeleteRequest,
    current_user: AuthenticatedUser = Depends(get_current_user),
    store: DataStore = Depends(get_store),
) -> dict[str, bool]:
    """Deactivate a Web Push subscription owned by the authenticated user."""
    removed = await store.deactivate_push_subscription(current_user.user_id, body.endpoint)
    return {"unsubscribed": removed}


@events_router.post("/entry", response_model=LocationPositionCheckResponse)
async def evaluate_location_entry(
    body: LocationPositionCheckRequest,
    current_user: AuthenticatedUser = Depends(get_current_user),
    settings: Settings = Depends(get_settings),
    store: DataStore = Depends(get_store),
) -> LocationPositionCheckResponse:
    """Evaluate ephemeral coordinates against enabled hospital geofences; never stores GPS trail."""
    rate_limiter.check(
        f"location_entry:{current_user.user_id}",
        limit=settings.rate_limit_location_events_per_minute,
        window_seconds=60,
    )

    user_settings = await store.get_location_settings(current_user.user_id)
    if not user_settings["location_reminders_enabled"]:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Location-based reminders are not enabled. Please grant consent first.",
        )

    now = datetime.now(UTC)
    reliable, reason = is_reading_reliable(
        accuracy_meters=body.accuracy_meters,
        recorded_at=body.recorded_at,
        max_accuracy_meters=settings.geofence_max_accuracy_meters,
        max_age_seconds=settings.geofence_max_position_age_seconds,
        now=now,
    )
    if not reliable:
        return LocationPositionCheckResponse(accepted=False, reason=reason, matches=[])

    hospitals = [h for h in await store.list_hospital_locations(current_user.user_id) if h["enabled"]]
    if not hospitals:
        return LocationPositionCheckResponse(accepted=True, matches=[])

    has_approved_brief = await store.has_approved_doctor_brief(current_user.user_id)
    subs = await store.list_active_push_subscriptions(current_user.user_id)
    matches: list[GeofenceEvaluationMatch] = []

    for hosp in hospitals:
        distance = haversine_distance_meters(
            body.latitude, body.longitude, hosp["latitude"], hosp["longitude"]
        )
        dist_int = int(round(distance))
        last_notified_dt = (
            datetime.fromisoformat(hosp["last_notified_at"]) if hosp.get("last_notified_at") else None
        )
        transition = evaluate_geofence_transition(
            distance_meters=distance,
            radius_meters=int(hosp["radius_meters"]),
            was_inside=bool(hosp.get("inside_geofence", False)),
            last_notified_at=last_notified_dt,
            cooldown_minutes=int(user_settings["cooldown_minutes"]),
            now=now,
        )

        delivery_status: str | None = None
        n_title: str | None = None
        n_body: str | None = None

        if transition.action == "entered_notified":
            n_title, n_body = build_hospital_notification_content(
                hospital_name=hosp["hospital_name"],
                has_linked_appointment=hosp.get("linked_reminder_id") is not None,
                linked_reminder_title=hosp.get("linked_reminder_title"),
                linked_reminder_due_at=hosp.get("linked_reminder_due_at"),
                has_approved_doctor_brief=has_approved_brief,
                notify_on_arrival=bool(user_settings["notify_on_arrival"]),
                notify_doctor_brief=bool(user_settings["notify_doctor_brief"]),
                notify_upcoming_appointment=bool(user_settings["notify_upcoming_appointment"]),
            )
            delivery_status, expired = await deliver_web_push_to_subscriptions(
                subscriptions=subs,
                title=n_title,
                body=n_body,
                url_path="/",
                settings=settings,
            )
            for ep in expired:
                await store.deactivate_push_subscription(current_user.user_id, ep)

            patch = {
                "inside_geofence": True,
                "last_entered_at": now.isoformat(),
                "last_notified_at": now.isoformat(),
            }
            await store.update_hospital_geofence_state(current_user.user_id, hosp["id"], patch)
            await store.create_location_event(
                current_user.user_id,
                {
                    "hospital_location_id": hosp["id"],
                    "event_type": "entered_notified",
                    "distance_meters": dist_int,
                    "notification_title": n_title,
                    "notification_body": n_body,
                    "delivery_status": delivery_status,
                },
            )
        elif transition.action == "entered_cooldown_skipped":
            await store.update_hospital_geofence_state(
                current_user.user_id,
                hosp["id"],
                {"inside_geofence": True, "last_entered_at": now.isoformat()},
            )
            await store.create_location_event(
                current_user.user_id,
                {
                    "hospital_location_id": hosp["id"],
                    "event_type": "entered_cooldown_skipped",
                    "distance_meters": dist_int,
                    "notification_title": None,
                    "notification_body": None,
                    "delivery_status": "skipped",
                },
            )
            delivery_status = "skipped"
        elif transition.action == "exited":
            await store.update_hospital_geofence_state(
                current_user.user_id,
                hosp["id"],
                {"inside_geofence": False, "last_exited_at": now.isoformat()},
            )
            await store.create_location_event(
                current_user.user_id,
                {
                    "hospital_location_id": hosp["id"],
                    "event_type": "exited",
                    "distance_meters": dist_int,
                    "notification_title": None,
                    "notification_body": None,
                    "delivery_status": "skipped",
                },
            )
            delivery_status = "skipped"

        matches.append(
            GeofenceEvaluationMatch(
                hospital_location_id=hosp["id"],
                hospital_name=hosp["hospital_name"],
                distance_meters=dist_int,
                radius_meters=int(hosp["radius_meters"]),
                action=transition.action,
                delivery_status=delivery_status,  # type: ignore[arg-type]
                notification_title=n_title,
                notification_body=n_body,
            )
        )

    return LocationPositionCheckResponse(accepted=True, matches=matches)


@events_router.get("", response_model=PaginatedResponse[LocationNotificationEventResponse])
async def list_location_events(
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    current_user: AuthenticatedUser = Depends(get_current_user),
    store: DataStore = Depends(get_store),
) -> PaginatedResponse[LocationNotificationEventResponse]:
    """List geofence entry/exit notification events owned by the authenticated user."""
    rows, total = await store.list_location_events(current_user.user_id, limit=limit, offset=offset)
    return PaginatedResponse(
        items=[LocationNotificationEventResponse(**r) for r in rows],
        total=total,
        limit=limit,
        offset=offset,
    )
