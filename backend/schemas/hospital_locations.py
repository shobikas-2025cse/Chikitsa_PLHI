"""Strict Pydantic schemas for Location-Based Hospital Reminders & Web Push."""

from __future__ import annotations

import math
from datetime import UTC, datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator


def _validate_finite_lat(value: float) -> float:
    if not math.isfinite(value) or value < -90.0 or value > 90.0:
        raise ValueError("latitude must be between -90 and 90")
    return value


def _validate_finite_lon(value: float) -> float:
    if not math.isfinite(value) or value < -180.0 or value > 180.0:
        raise ValueError("longitude must be between -180 and 180")
    return value


class HospitalSearchResult(BaseModel):
    """Hospital search candidate returned from OpenStreetMap Nominatim proxy."""

    display_name: str
    hospital_name: str
    address: str
    latitude: float
    longitude: float


class NearbyHospitalSearchResult(BaseModel):
    """Real nearby hospital/clinic discovered via OpenStreetMap Overpass API."""

    hospital_name: str
    address: str | None = None
    latitude: float
    longitude: float
    distance_meters: int
    facility_type: str = "hospital"
    phone: str | None = None
    website: str | None = None
    emergency: str | None = None
    opening_hours: str | None = None
    directions_url: str
    source: Literal["openstreetmap_overpass"] = "openstreetmap_overpass"


class NearbyHospitalSearchResponse(BaseModel):
    """Response wrapper for nearby OpenStreetMap hospital lookup."""

    radius_meters: int
    count: int
    results: list[NearbyHospitalSearchResult] = Field(default_factory=list)


class ResolvedPlace(BaseModel):
    """Geocoded place coordinates from OpenStreetMap Nominatim."""

    display_name: str
    latitude: float
    longitude: float


class PlaceHospitalSearchResponse(BaseModel):
    """Response for geocoded place search + nearby OpenStreetMap hospitals."""

    query: str
    radius_meters: int
    resolved_place: ResolvedPlace | None = None
    count: int
    results: list[NearbyHospitalSearchResult] = Field(default_factory=list)


class HospitalLocationCreateRequest(BaseModel):
    """Create a saved hospital geofence location."""

    model_config = ConfigDict(extra="forbid")

    hospital_name: str = Field(min_length=1, max_length=160)
    address: str | None = Field(default=None, max_length=500)
    latitude: float
    longitude: float
    radius_meters: int = Field(default=500, ge=100, le=10000)
    linked_reminder_id: UUID | None = None
    enabled: bool = True

    @field_validator("hospital_name")
    @classmethod
    def clean_name(cls, value: str) -> str:
        trimmed = value.strip()
        if not trimmed:
            raise ValueError("hospital_name cannot be blank")
        return trimmed

    @field_validator("latitude")
    @classmethod
    def check_lat(cls, value: float) -> float:
        return _validate_finite_lat(value)

    @field_validator("longitude")
    @classmethod
    def check_lon(cls, value: float) -> float:
        return _validate_finite_lon(value)


class HospitalLocationUpdateRequest(BaseModel):
    """Update a saved hospital geofence location."""

    model_config = ConfigDict(extra="forbid")

    hospital_name: str = Field(min_length=1, max_length=160)
    address: str | None = Field(default=None, max_length=500)
    latitude: float
    longitude: float
    radius_meters: int = Field(default=500, ge=100, le=10000)
    linked_reminder_id: UUID | None = None
    enabled: bool = True

    @field_validator("hospital_name")
    @classmethod
    def clean_name(cls, value: str) -> str:
        trimmed = value.strip()
        if not trimmed:
            raise ValueError("hospital_name cannot be blank")
        return trimmed

    @field_validator("latitude")
    @classmethod
    def check_lat(cls, value: float) -> float:
        return _validate_finite_lat(value)

    @field_validator("longitude")
    @classmethod
    def check_lon(cls, value: float) -> float:
        return _validate_finite_lon(value)


class HospitalLocationResponse(BaseModel):
    """Persisted hospital geofence location."""

    id: str
    hospital_name: str
    address: str | None = None
    latitude: float
    longitude: float
    radius_meters: int
    linked_reminder_id: str | None = None
    linked_reminder_title: str | None = None
    linked_reminder_due_at: datetime | None = None
    enabled: bool
    inside_geofence: bool
    last_entered_at: datetime | None = None
    last_exited_at: datetime | None = None
    last_notified_at: datetime | None = None
    created_at: datetime
    updated_at: datetime


class LocationReminderSettingsResponse(BaseModel):
    """Per-user location consent and notification preferences."""

    location_reminders_enabled: bool
    consent_granted_at: datetime | None = None
    consent_revoked_at: datetime | None = None
    cooldown_minutes: int
    notify_on_arrival: bool
    notify_doctor_brief: bool
    notify_upcoming_appointment: bool
    has_active_push_subscription: bool = False


class LocationPreferencesUpdateRequest(BaseModel):
    """Update notification preferences and cooldown without bypassing location consent."""

    model_config = ConfigDict(extra="forbid")

    cooldown_minutes: int = Field(default=180, ge=15, le=1440)
    notify_on_arrival: bool = True
    notify_doctor_brief: bool = True
    notify_upcoming_appointment: bool = True


class PushSubscriptionKeys(BaseModel):
    model_config = ConfigDict(extra="forbid")

    p256dh: str = Field(min_length=10, max_length=512)
    auth: str = Field(min_length=8, max_length=256)


class PushSubscriptionCreateRequest(BaseModel):
    """Authenticated Web Push (or future mobile push) subscription registration."""

    model_config = ConfigDict(extra="forbid")

    endpoint: str = Field(min_length=10, max_length=2048)
    keys: PushSubscriptionKeys
    platform: Literal["web", "android", "ios"] = "web"

    @field_validator("endpoint")
    @classmethod
    def validate_https_endpoint(cls, value: str) -> str:
        trimmed = value.strip()
        if not trimmed.startswith("https://"):
            raise ValueError("Push subscription endpoint must use https://")
        return trimmed


class PushSubscriptionDeleteRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    endpoint: str = Field(min_length=10, max_length=2048)


class LocationPositionCheckRequest(BaseModel):
    """Current device position evaluated ephemerally in memory (NEVER persisted as trail)."""

    model_config = ConfigDict(extra="forbid")

    latitude: float
    longitude: float
    accuracy_meters: float = Field(ge=0.0, le=50000.0)
    recorded_at: datetime

    @field_validator("latitude")
    @classmethod
    def check_lat(cls, value: float) -> float:
        return _validate_finite_lat(value)

    @field_validator("longitude")
    @classmethod
    def check_lon(cls, value: float) -> float:
        return _validate_finite_lon(value)

    @field_validator("recorded_at")
    @classmethod
    def normalize_ts(cls, value: datetime) -> datetime:
        return value if value.tzinfo is not None else value.replace(tzinfo=UTC)


class LocationNotificationEventResponse(BaseModel):
    """Recorded geofence entry/exit/notification event (no user GPS trail)."""

    id: str
    hospital_location_id: str
    hospital_name: str | None = None
    event_type: Literal[
        "entered_notified",
        "entered_cooldown_skipped",
        "exited",
        "unreliable_reading_ignored",
    ]
    distance_meters: int
    notification_title: str | None = None
    notification_body: str | None = None
    delivery_status: Literal["sent", "no_subscription", "skipped", "failed"]
    created_at: datetime


class GeofenceEvaluationMatch(BaseModel):
    hospital_location_id: str
    hospital_name: str
    distance_meters: int
    radius_meters: int
    action: Literal[
        "entered_notified",
        "entered_cooldown_skipped",
        "remained_inside",
        "exited",
        "outside",
    ]
    delivery_status: Literal["sent", "no_subscription", "skipped", "failed"] | None = None
    notification_title: str | None = None
    notification_body: str | None = None


class LocationPositionCheckResponse(BaseModel):
    """Result of evaluating current device position against user's enabled hospital geofences."""

    accepted: bool
    reason: str | None = None
    matches: list[GeofenceEvaluationMatch] = Field(default_factory=list)
