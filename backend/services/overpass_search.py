"""OpenStreetMap Overpass API nearby hospital search client with policy-friendly caching."""

from __future__ import annotations

import logging
import time
from typing import Any

import httpx

from backend.services.geofence import haversine_distance_meters

logger = logging.getLogger(__name__)

# Short TTL cache keyed by rounded (~110 m grid) coords + radius to reduce repeat Overpass load.
_OVERPASS_CACHE: dict[tuple[float, float, int], tuple[float, list[dict[str, Any]]]] = {}
_GEOCODE_CACHE: dict[str, tuple[float, dict[str, Any] | None]] = {}


def clear_overpass_cache() -> None:
    """Clear cached Overpass and Nominatim place lookup results (used in automated tests)."""
    _OVERPASS_CACHE.clear()
    _GEOCODE_CACHE.clear()


async def geocode_place_nominatim(
    *,
    query: str,
    cache_ttl_seconds: int = 300,
) -> dict[str, Any] | None:
    """Geocode a place name, area, locality, PIN code, or address via OpenStreetMap Nominatim."""
    normalized = " ".join(query.strip().split())
    if len(normalized) < 2:
        return None

    cache_key = normalized.lower()
    now_mono = time.monotonic()
    cached = _GEOCODE_CACHE.get(cache_key)
    if cached and (now_mono - cached[0]) < cache_ttl_seconds:
        return cached[1]

    async with httpx.AsyncClient(timeout=10.0) as client:
        resp = await client.get(
            "https://nominatim.openstreetmap.org/search",
            params={"q": normalized, "format": "jsonv2", "limit": "5", "addressdetails": "1"},
            headers={"User-Agent": "Chikitsa-PLHI/1.0 (https://chikitsa.in)"},
        )
    resp.raise_for_status()
    raw_items = resp.json()

    resolved: dict[str, Any] | None = None
    for item in raw_items if isinstance(raw_items, list) else []:
        try:
            lat = float(item["lat"])
            lon = float(item["lon"])
        except (KeyError, TypeError, ValueError):
            continue
        display_name = str(item.get("display_name") or normalized).strip()[:300]
        resolved = {
            "display_name": display_name,
            "latitude": lat,
            "longitude": lon,
        }
        break

    _GEOCODE_CACHE[cache_key] = (now_mono, resolved)
    return resolved


def _extract_address(tags: dict[str, Any]) -> str | None:
    full = str(tags.get("addr:full") or "").strip()
    if full:
        return full[:500]
    parts = [
        str(tags.get("addr:housenumber") or "").strip(),
        str(tags.get("addr:street") or "").strip(),
        str(tags.get("addr:suburb") or tags.get("addr:neighbourhood") or "").strip(),
        str(tags.get("addr:city") or tags.get("addr:town") or tags.get("addr:village") or "").strip(),
        str(tags.get("addr:state") or "").strip(),
        str(tags.get("addr:postcode") or "").strip(),
    ]
    joined = ", ".join(p for p in parts if p)
    return joined[:500] if joined else None


def _sanitize_url(raw: Any) -> str | None:
    text = str(raw or "").strip()
    if text.startswith(("https://", "http://")):
        return text[:300]
    return None


async def fetch_nearby_hospitals_overpass(
    *,
    latitude: float,
    longitude: float,
    radius_meters: int,
    overpass_url: str,
    cache_ttl_seconds: int,
) -> list[dict[str, Any]]:
    """Query OpenStreetMap Overpass API for real hospitals/clinics near given coordinates."""
    cache_key = (round(latitude, 3), round(longitude, 3), radius_meters)
    now_mono = time.monotonic()
    cached = _OVERPASS_CACHE.get(cache_key)
    if cached and (now_mono - cached[0]) < cache_ttl_seconds:
        base_items = cached[1]
    else:
        query = (
            "[out:json][timeout:12];"
            "("
            f'node["amenity"~"^(hospital|clinic)$"]["name"](around:{radius_meters},{latitude},{longitude});'
            f'way["amenity"~"^(hospital|clinic)$"]["name"](around:{radius_meters},{latitude},{longitude});'
            f'relation["amenity"~"^(hospital|clinic)$"]["name"](around:{radius_meters},{latitude},{longitude});'
            ");"
            "out center tags 40;"
        )
        async with httpx.AsyncClient(timeout=15.0) as client:
            resp = await client.post(
                overpass_url,
                data={"data": query},
                headers={"User-Agent": "Chikitsa-PLHI/1.0 (https://chikitsa.in)"},
            )
        resp.raise_for_status()
        payload = resp.json()
        raw_elements = payload.get("elements", []) if isinstance(payload, dict) else []
        base_items = []
        seen_names: set[str] = set()
        for el in raw_elements:
            if not isinstance(el, dict):
                continue
            raw_tags = el.get("tags")
            tags: dict[str, Any] = raw_tags if isinstance(raw_tags, dict) else {}
            name = str(tags.get("name") or "").strip()[:160]
            if not name:
                continue
            lat_val = el.get("lat")
            lon_val = el.get("lon")
            if (lat_val is None or lon_val is None) and isinstance(el.get("center"), dict):
                lat_val = el["center"].get("lat")
                lon_val = el["center"].get("lon")
            try:
                h_lat = float(lat_val)  # type: ignore[arg-type]
                h_lon = float(lon_val)  # type: ignore[arg-type]
            except (TypeError, ValueError):
                continue
            dedup_key = f"{name.lower()}:{round(h_lat, 3)}:{round(h_lon, 3)}"
            if dedup_key in seen_names:
                continue
            seen_names.add(dedup_key)

            phone_raw = tags.get("phone") or tags.get("contact:phone") or tags.get("mobile")
            phone = str(phone_raw).strip()[:80] if phone_raw else None
            website = _sanitize_url(tags.get("website") or tags.get("contact:website"))
            emergency = str(tags.get("emergency") or "").strip()[:40] or None
            opening_hours = str(tags.get("opening_hours") or "").strip()[:120] or None
            facility_type = str(tags.get("amenity") or "hospital").strip()[:40]

            base_items.append(
                {
                    "hospital_name": name,
                    "address": _extract_address(tags),
                    "latitude": h_lat,
                    "longitude": h_lon,
                    "facility_type": facility_type,
                    "phone": phone,
                    "website": website,
                    "emergency": emergency,
                    "opening_hours": opening_hours,
                }
            )
        _OVERPASS_CACHE[cache_key] = (now_mono, base_items)

    results: list[dict[str, Any]] = []
    for item in base_items:
        dist = haversine_distance_meters(latitude, longitude, item["latitude"], item["longitude"])
        if dist <= radius_meters + 50:  # slight tolerance around search boundary
            results.append(
                {
                    **item,
                    "distance_meters": int(round(dist)),
                    "directions_url": (
                        f"https://www.openstreetmap.org/directions"
                        f"?from={latitude:.6f},{longitude:.6f}"
                        f"&to={item['latitude']:.6f},{item['longitude']:.6f}&route=car"
                    ),
                    "source": "openstreetmap_overpass",
                }
            )
    results.sort(key=lambda r: r["distance_meters"])
    return results
