"""Pure Haversine distance calculation and GPS reliability / geofence transition logic."""

from __future__ import annotations

import math
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Literal

EARTH_RADIUS_METERS = 6_371_000.0


def haversine_distance_meters(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Calculate great-circle distance in meters between two WGS84 coordinates."""
    phi1 = math.radians(lat1)
    phi2 = math.radians(lat2)
    d_phi = math.radians(lat2 - lat1)
    d_lambda = math.radians(lon2 - lon1)
    a = (
        math.sin(d_phi / 2.0) ** 2
        + math.cos(phi1) * math.cos(phi2) * (math.sin(d_lambda / 2.0) ** 2)
    )
    c = 2.0 * math.atan2(math.sqrt(a), math.sqrt(1.0 - a))
    return EARTH_RADIUS_METERS * c


def is_reading_reliable(
    *,
    accuracy_meters: float,
    recorded_at: datetime,
    max_accuracy_meters: float,
    max_age_seconds: int,
    now: datetime | None = None,
) -> tuple[bool, str | None]:
    """Reject coarse, stale, or future-skewed GPS readings before geofence evaluation."""
    ref_now = now or datetime.now(UTC)
    ts = recorded_at if recorded_at.tzinfo is not None else recorded_at.replace(tzinfo=UTC)

    if accuracy_meters > max_accuracy_meters:
        return (
            False,
            f"GPS accuracy ({int(round(accuracy_meters))} m) exceeds reliability threshold ({int(max_accuracy_meters)} m).",
        )
    if ts < ref_now - timedelta(seconds=max_age_seconds):
        return False, "Location reading is stale."
    if ts > ref_now + timedelta(seconds=60):
        return False, "Location reading timestamp is in the future."
    return True, None


@dataclass(frozen=True)
class GeofenceTransition:
    action: Literal[
        "entered_notified",
        "entered_cooldown_skipped",
        "remained_inside",
        "exited",
        "outside",
    ]
    new_inside_geofence: bool
    should_notify: bool


def evaluate_geofence_transition(
    *,
    distance_meters: float,
    radius_meters: int,
    was_inside: bool,
    last_notified_at: datetime | None,
    cooldown_minutes: int,
    now: datetime | None = None,
) -> GeofenceTransition:
    """Compute entry/exit state transition with boundary hysteresis and cooldown."""
    ref_now = now or datetime.now(UTC)
    exit_hysteresis = max(25.0, radius_meters * 0.1)

    if distance_meters <= radius_meters:
        if was_inside:
            return GeofenceTransition(
                action="remained_inside",
                new_inside_geofence=True,
                should_notify=False,
            )
        if last_notified_at is not None:
            last_dt = (
                last_notified_at
                if last_notified_at.tzinfo is not None
                else last_notified_at.replace(tzinfo=UTC)
            )
            if (ref_now - last_dt) < timedelta(minutes=cooldown_minutes):
                return GeofenceTransition(
                    action="entered_cooldown_skipped",
                    new_inside_geofence=True,
                    should_notify=False,
                )
        return GeofenceTransition(
            action="entered_notified",
            new_inside_geofence=True,
            should_notify=True,
        )

    if was_inside and distance_meters > (radius_meters + exit_hysteresis):
        return GeofenceTransition(
            action="exited",
            new_inside_geofence=False,
            should_notify=False,
        )

    return GeofenceTransition(
        action="remained_inside" if was_inside else "outside",
        new_inside_geofence=was_inside,
        should_notify=False,
    )
