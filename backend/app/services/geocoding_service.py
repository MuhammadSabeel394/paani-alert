import logging
import threading
import time
from typing import Any, Dict, List, Optional, Tuple

import httpx

from app.core.config import get_settings
from app.core.geo import (
    KARACHI_BOUNDS,
    KARACHI_LOCALITIES,
    haversine_meters,
    is_within_karachi,
    lookup_district_for_locality,
    nearest_karachi_locality,
    normalize_district_name,
)

logger = logging.getLogger(__name__)

# In-memory cache + polite rate limiter for OpenStreetMap Nominatim usage policy
_SEARCH_CACHE: Dict[str, Tuple[float, Dict[str, Any]]] = {}
_CACHE_TTL_SECONDS = 900.0
_REV_CACHE: Dict[Tuple[float, float], Tuple[float, Dict[str, Any]]] = {}
_REV_TTL_SECONDS = 3600.0
_RATE_LOCK = threading.Lock()
_LAST_NOMINATIM_CALL = 0.0
_MIN_NOMINATIM_INTERVAL = 0.85


def _throttle_nominatim() -> None:
    global _LAST_NOMINATIM_CALL
    with _RATE_LOCK:
        now = time.monotonic()
        elapsed = now - _LAST_NOMINATIM_CALL
        if elapsed < _MIN_NOMINATIM_INTERVAL:
            time.sleep(_MIN_NOMINATIM_INTERVAL - elapsed)
        _LAST_NOMINATIM_CALL = time.monotonic()


def _extract_location_hierarchy(
    item: Dict[str, Any],
    lat: float,
    lng: float,
) -> Dict[str, Any]:
    """
    Parse a Nominatim geocoding item into PAANI ALERT's 5-level location hierarchy:
      1. area (Broad administrative district, e.g., Karachi East)
      2. locality (Neighborhood/suburb, e.g., Gurumandir / Jamshed Quarters)
      3. place_name (Specific landmark/place, e.g., Islamia College, Bonni Masjid)
      4. address_hint (Road/street hint if distinct)
      5. latitude / longitude
    """
    addr = item.get("address") or {}
    namedetails = item.get("namedetails") or {}
    nearest = nearest_karachi_locality(lat, lng)

    # Specific place / landmark name
    place_name = (
        namedetails.get("name:en")
        or item.get("name")
        or namedetails.get("name")
        or addr.get("amenity")
        or addr.get("mosque")
        or addr.get("school")
        or addr.get("college")
        or addr.get("hospital")
        or addr.get("building")
        or addr.get("shop")
        or addr.get("road")
        or ""
    ).strip()

    # Broader neighborhood / locality (prefer genuine suburb/quarter/neighbourhood)
    locality_raw = (
        addr.get("neighbourhood")
        or addr.get("quarter")
        or addr.get("suburb")
        or addr.get("residential")
        or addr.get("city_block")
        or addr.get("borough")
        or ""
    ).strip()

    # Avoid duplicating place_name as locality if Nominatim gave identical text
    if locality_raw and place_name and locality_raw.lower() == place_name.lower():
        locality_raw = (addr.get("suburb") or addr.get("quarter") or "").strip()

    # Clean generic labels like "Karachi" from locality
    if locality_raw.lower() in ("karachi", "karachi division", "sindh", "pakistan"):
        locality_raw = ""

    locality = locality_raw or str(nearest["name"])

    # Administrative district (broad area)
    district = (
        normalize_district_name(str(addr.get("city_district") or ""))
        or normalize_district_name(str(addr.get("county") or ""))
        or normalize_district_name(str(addr.get("state_district") or ""))
        or lookup_district_for_locality(locality)
        or lookup_district_for_locality(place_name)
        or str(nearest["area"])
    )

    road = str(addr.get("road") or addr.get("pedestrian") or "").strip()
    address_hint = road if (road and road.lower() != place_name.lower()) else ""

    # Short secondary display line for dropdown UI
    subtitle_parts: List[str] = []
    if locality and locality.lower() != place_name.lower():
        subtitle_parts.append(locality)
    if address_hint and address_hint.lower() not in [p.lower() for p in subtitle_parts]:
        subtitle_parts.append(address_hint)
    if district and district.lower() not in [p.lower() for p in subtitle_parts]:
        subtitle_parts.append(district)

    place_type = str(item.get("type") or item.get("category") or "place").replace("_", " ").title()

    return {
        "place_name": place_name or locality,
        "locality": locality,
        "area": district,
        "address_hint": address_hint,
        "display_name": str(item.get("display_name") or "")[:240],
        "subtitle": ", ".join(subtitle_parts),
        "place_type": place_type,
        "latitude": round(lat, 6),
        "longitude": round(lng, 6),
        "source": "nominatim",
    }


def _local_fallback_matches(query: str, limit: int) -> List[Dict[str, Any]]:
    q = query.strip().lower()
    if not q:
        return []
    scored: List[Tuple[int, Dict[str, Any]]] = []
    for loc in KARACHI_LOCALITIES:
        name = str(loc["name"])
        area = str(loc["area"])
        kws = [str(k).lower() for k in loc.get("keywords", [])]
        score = 0
        if name.lower() == q:
            score = 100
        elif name.lower().startswith(q):
            score = 80
        elif q in name.lower():
            score = 60
        elif any(q in k for k in kws):
            score = 50
        elif q in area.lower():
            score = 20

        if score > 0:
            scored.append(
                (
                    score,
                    {
                        "place_name": name,
                        "locality": name,
                        "area": area,
                        "address_hint": "",
                        "display_name": f"{name}, {area}, Karachi, Pakistan",
                        "subtitle": f"{area}, Karachi",
                        "place_type": "Neighborhood",
                        "latitude": float(loc["lat"]),
                        "longitude": float(loc["lng"]),
                        "source": "local_lookup",
                    },
                )
            )
    scored.sort(key=lambda x: (-x[0], x[1]["place_name"]))
    return [item for _, item in scored[:limit]]


def _nominatim_query(q: str, limit: int) -> List[Dict[str, Any]]:
    settings = get_settings()
    _throttle_nominatim()
    # Karachi viewbox: left(lng_min), top(lat_max), right(lng_max), bottom(lat_min)
    viewbox = (
        f"{KARACHI_BOUNDS['lng_min']},{KARACHI_BOUNDS['lat_max']},"
        f"{KARACHI_BOUNDS['lng_max']},{KARACHI_BOUNDS['lat_min']}"
    )
    resp = httpx.get(
        f"{settings.GEOCODING_BASE_URL.rstrip('/')}/search",
        params={
            "q": q,
            "format": "jsonv2",
            "addressdetails": 1,
            "namedetails": 1,
            "countrycodes": "pk",
            "viewbox": viewbox,
            "bounded": 1,
            "limit": min(max(limit, 1), 15),
            "accept-language": "en",
        },
        headers={"User-Agent": settings.GEOCODING_USER_AGENT},
        timeout=settings.GEOCODING_TIMEOUT_SECONDS,
    )
    if resp.status_code != 200:
        raise RuntimeError(f"Geocoding service returned HTTP {resp.status_code}")
    raw = resp.json()
    return raw if isinstance(raw, list) else []


def search_karachi_places(query: str, limit: int = 8) -> Dict[str, Any]:
    """
    Google Maps-style dynamic place search restricted to Karachi, Pakistan.
    Supports neighborhoods, roads, blocks, colleges, mosques, hospitals, markets, and landmarks.
    """
    clean = query.strip()
    if len(clean) < 2:
        return {"query": clean, "results": [], "source": "none", "error": None}

    cache_key = f"{clean.lower()}|{limit}"
    now = time.monotonic()
    cached = _SEARCH_CACHE.get(cache_key)
    if cached and (now - cached[0]) < _CACHE_TTL_SECONDS:
        return cached[1]

    settings = get_settings()
    results: List[Dict[str, Any]] = []
    error_msg: Optional[str] = None
    source = settings.GEOCODING_PROVIDER

    if settings.GEOCODING_PROVIDER.lower() == "nominatim":
        try:
            raw_items = _nominatim_query(f"{clean}, Karachi", limit=limit)
            # If "<query>, Karachi" is too strict (e.g. Urdu or unusual spacing), retry bare query bounded to Karachi viewbox
            if not raw_items:
                raw_items = _nominatim_query(clean, limit=limit)

            seen_keys = set()
            for item in raw_items:
                try:
                    lat = float(item["lat"])
                    lng = float(item["lon"])
                except (KeyError, ValueError, TypeError):
                    continue
                if not is_within_karachi(lat, lng):
                    continue
                parsed = _extract_location_hierarchy(item, lat, lng)
                dedup_key = (
                    parsed["place_name"].lower(),
                    parsed["locality"].lower(),
                    round(lat, 3),
                    round(lng, 3),
                )
                if dedup_key in seen_keys:
                    continue
                seen_keys.add(dedup_key)
                results.append(parsed)
                if len(results) >= limit:
                    break
        except Exception as exc:
            error_msg = f"Geocoding lookup temporarily unavailable ({type(exc).__name__})."
            logger.warning("Place search geocoding failed for '%s': %s", clean, exc)

    # Supplement / fallback with curated local Karachi dataset ONLY if geocoder returned empty or errored
    if not results:
        fallback = _local_fallback_matches(clean, limit=limit)
        if fallback:
            results = fallback
            source = "local_lookup"
    elif len(results) < 3:
        fallback = _local_fallback_matches(clean, limit=limit - len(results))
        existing_names = {r["place_name"].lower() for r in results}
        for fb in fallback:
            if fb["place_name"].lower() not in existing_names:
                results.append(fb)
                source = "mixed"

    payload = {
        "query": clean,
        "results": results[:limit],
        "source": source,
        "provider": settings.GEOCODING_PROVIDER,
        "error": error_msg,
    }
    if not error_msg:
        _SEARCH_CACHE[cache_key] = (now, payload)
    return payload


def reverse_geocode_place(lat: float, lng: float) -> Dict[str, Any]:
    """
    Reverse geocode a draggable map pin or GPS location into the full 5-level hierarchy.
    """
    cache_key = (round(lat, 4), round(lng, 4))
    now = time.monotonic()
    cached = _REV_CACHE.get(cache_key)
    if cached and (now - cached[0]) < _REV_TTL_SECONDS:
        return cached[1]

    nearest = nearest_karachi_locality(lat, lng)
    dist_m = round(haversine_meters(lat, lng, float(nearest["lat"]), float(nearest["lng"])))
    result: Dict[str, Any] = {
        "area": str(nearest["area"]),
        "locality": str(nearest["name"]),
        "place_name": str(nearest["name"]),
        "suggested_locality": str(nearest["name"]),
        "address_hint": "",
        "display_name": f"{nearest['name']}, {nearest['area']}, Karachi, Pakistan",
        "distance_to_locality_m": dist_m,
        "source": "local_lookup",
    }

    settings = get_settings()
    if settings.GEOCODING_PROVIDER.lower() == "nominatim":
        try:
            _throttle_nominatim()
            resp = httpx.get(
                f"{settings.GEOCODING_BASE_URL.rstrip('/')}/reverse",
                params={
                    "lat": lat,
                    "lon": lng,
                    "format": "jsonv2",
                    "zoom": 18,
                    "addressdetails": 1,
                    "namedetails": 1,
                    "accept-language": "en",
                },
                headers={"User-Agent": settings.GEOCODING_USER_AGENT},
                timeout=settings.GEOCODING_TIMEOUT_SECONDS,
            )
            if resp.status_code == 200:
                data = resp.json()
                parsed = _extract_location_hierarchy(data, lat, lng)
                result = {
                    "area": parsed["area"],
                    "locality": parsed["locality"],
                    "place_name": parsed["place_name"],
                    "suggested_locality": str(nearest["name"]) if dist_m < 1800 else parsed["locality"],
                    "address_hint": parsed["address_hint"],
                    "display_name": parsed["display_name"],
                    "distance_to_locality_m": dist_m,
                    "source": "nominatim",
                }
        except Exception as exc:
            logger.warning("Reverse geocoding failed for (%s, %s): %s", lat, lng, exc)

    _REV_CACHE[cache_key] = (now, result)
    return result
