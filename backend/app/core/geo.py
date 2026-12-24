import math
import time
from typing import Dict, List, Optional, Tuple

import httpx

from app.core.config import get_settings

# Approximate bounding box for Greater Karachi Metropolitan Region
KARACHI_BOUNDS = {
    "lat_min": 24.72,
    "lat_max": 25.18,
    "lng_min": 66.65,
    "lng_max": 67.55,
}

KARACHI_CENTER = (24.8607, 67.0011)

# Broad Administrative Areas (Districts) of Karachi
KARACHI_DISTRICTS: List[Dict[str, object]] = [
    {"name": "Karachi East", "short_name": "East", "lat": 24.9060, "lng": 67.0880},
    {"name": "Karachi Central", "short_name": "Central", "lat": 24.9330, "lng": 67.0480},
    {"name": "Karachi South", "short_name": "South", "lat": 24.8420, "lng": 67.0220},
    {"name": "Karachi West", "short_name": "West", "lat": 24.9620, "lng": 66.9880},
    {"name": "Korangi", "short_name": "Korangi", "lat": 24.8450, "lng": 67.1520},
    {"name": "Malir", "short_name": "Malir", "lat": 24.8940, "lng": 67.2100},
    {"name": "Keamari", "short_name": "Keamari", "lat": 24.8790, "lng": 66.9420},
]

DISTRICT_NAMES = [str(d["name"]) for d in KARACHI_DISTRICTS]

_DISTRICT_ALIAS_MAP: Dict[str, str] = {
    "east": "Karachi East",
    "karachi east": "Karachi East",
    "district east": "Karachi East",
    "central": "Karachi Central",
    "karachi central": "Karachi Central",
    "district central": "Karachi Central",
    "south": "Karachi South",
    "karachi south": "Karachi South",
    "district south": "Karachi South",
    "west": "Karachi West",
    "karachi west": "Karachi West",
    "district west": "Karachi West",
    "korangi": "Korangi",
    "district korangi": "Korangi",
    "karachi korangi": "Korangi",
    "malir": "Malir",
    "district malir": "Malir",
    "karachi malir": "Malir",
    "keamari": "Keamari",
    "kemari": "Keamari",
    "district keamari": "Keamari",
}

# Comprehensive Karachi localities, neighborhoods & major landmarks
KARACHI_LOCALITIES: List[Dict[str, object]] = [
    # --- Karachi East ---
    {"name": "Jamshed Road", "area": "Karachi East", "lat": 24.8812, "lng": 67.0439, "keywords": ["bonni masjid", "jamshed quarters", "teen hatti", "جمشید روڈ"]},
    {"name": "Islamia College", "area": "Karachi East", "lat": 24.8794, "lng": 67.0422, "keywords": ["islamia science college", "jamshed road", "اسلامیہ کالج"]},
    {"name": "Guru Mandir", "area": "Karachi East", "lat": 24.8816, "lng": 67.0372, "keywords": ["gurumandir", "chowrangi", "گرو مندر"]},
    {"name": "Soldier Bazaar", "area": "Karachi East", "lat": 24.8732, "lng": 67.0315, "keywords": ["soldier bazar", "numaish", "سولجر بازار"]},
    {"name": "Patel Para", "area": "Karachi East", "lat": 24.8878, "lng": 67.0425, "keywords": ["patelpara", "lasbela", "پٹیل پاڑہ"]},
    {"name": "Bahadurabad", "area": "Karachi East", "lat": 24.8825, "lng": 67.0694, "keywords": ["bahadur yar jang", "char minar", "بہادرآباد"]},
    {"name": "Tariq Road", "area": "Karachi East", "lat": 24.8711, "lng": 67.0574, "keywords": ["pechs block 2", "dolmen", "طارق روڈ"]},
    {"name": "PECHS", "area": "Karachi East", "lat": 24.8719, "lng": 67.0596, "keywords": ["block 2", "block 6", "nursery", "shahrah e faisal"]},
    {"name": "SMCHS", "area": "Karachi East", "lat": 24.8648, "lng": 67.0566, "keywords": ["sindhi muslim", "sindhi muslim society"]},
    {"name": "Karsaz", "area": "Karachi East", "lat": 24.8832, "lng": 67.0885, "keywords": ["habib ibrahim", "dalmia", "کارساز"]},
    {"name": "Dalmia", "area": "Karachi East", "lat": 24.8965, "lng": 67.0938, "keywords": ["shanti nagar", "stadium road"]},
    {"name": "KDA Scheme 1", "area": "Karachi East", "lat": 24.8855, "lng": 67.0785, "keywords": ["scheme 1", "national stadium"]},
    {"name": "Gulshan-e-Iqbal", "area": "Karachi East", "lat": 24.9180, "lng": 67.0971, "keywords": ["gulshan", "nipa", "disco bakery", "maskan", "گلشن اقبال"]},
    {"name": "NIPA", "area": "Karachi East", "lat": 24.9177, "lng": 67.0968, "keywords": ["nipa chowrangi", "rashid minhas", "gulshan"]},
    {"name": "Hassan Square", "area": "Karachi East", "lat": 24.9016, "lng": 67.0772, "keywords": ["civic centre", "expo centre", "university road"]},
    {"name": "University Road", "area": "Karachi East", "lat": 24.9225, "lng": 67.1060, "keywords": ["safari park", "samama", "ned", "ku"]},
    {"name": "Gulistan-e-Johar", "area": "Karachi East", "lat": 24.9186, "lng": 67.1292, "keywords": ["johar", "jauhar", "kamran chowrangi", "perfume chowk", "گلستان جوہر"]},
    {"name": "Jauhar Chowrangi", "area": "Karachi East", "lat": 24.9163, "lng": 67.1211, "keywords": ["johar more", "millennium mall", "johar"]},
    {"name": "Pehlwan Goth", "area": "Karachi East", "lat": 24.9080, "lng": 67.1390, "keywords": ["johar", "airport road"]},
    {"name": "Mosamiyat", "area": "Karachi East", "lat": 24.9410, "lng": 67.1155, "keywords": ["mausamiyat", "gulzar e hijri", "scheme 33"]},
    {"name": "Safoora Goth", "area": "Karachi East", "lat": 24.9482, "lng": 67.1456, "keywords": ["safoora chowrangi", "scheme 33"]},
    {"name": "Scheme 33", "area": "Karachi East", "lat": 24.9602, "lng": 67.1455, "keywords": ["gulzar e hijri", "sachall goth", "سکیم 33"]},
    {"name": "PIB Colony", "area": "Karachi East", "lat": 24.8923, "lng": 67.0581, "keywords": ["pib", "jail chowrangi", "martin quarters"]},
    {"name": "Jail Chowrangi", "area": "Karachi East", "lat": 24.8924, "lng": 67.0537, "keywords": ["central jail", "shaheed e millat"]},
    {"name": "Numaish", "area": "Karachi East", "lat": 24.8726, "lng": 67.0372, "keywords": ["numaish chowrangi", "mazar e quaid", "نمائش"]},
    {"name": "Mehmoodabad", "area": "Karachi East", "lat": 24.8551, "lng": 67.0744, "keywords": ["channa goth", "manzoor colony", "محمودآباد"]},
    {"name": "Manzoor Colony", "area": "Karachi East", "lat": 24.8594, "lng": 67.0847, "keywords": ["akhtar colony", "korangi road"]},
    {"name": "Akhtar Colony", "area": "Karachi East", "lat": 24.8478, "lng": 67.0785, "keywords": ["defence view", "kpt interchange"]},
    {"name": "Defence View", "area": "Karachi East", "lat": 24.8442, "lng": 67.0825, "keywords": ["phase 1", "phase 2", "iqra"]},

    # --- Karachi Central ---
    {"name": "North Nazimabad", "area": "Karachi Central", "lat": 24.9372, "lng": 67.0394, "keywords": ["hyderi", "kda chowrangi", "five star", "sakhi hasan", "نارتھ ناظم آباد"]},
    {"name": "Nazimabad", "area": "Karachi Central", "lat": 24.9107, "lng": 67.0311, "keywords": ["nazimabad no 1", "nazimabad no 2", "nazimabad no 4", "petrol pump", "ناظم آباد"]},
    {"name": "Liaquatabad", "area": "Karachi Central", "lat": 24.9061, "lng": 67.0462, "keywords": ["lalukhet", "dak khana", "10 number", "لیاقت آباد"]},
    {"name": "Teen Hatti", "area": "Karachi Central", "lat": 24.8949, "lng": 67.0460, "keywords": ["teenhatti", "lyari river", "تین ہٹی"]},
    {"name": "Federal B Area", "area": "Karachi Central", "lat": 24.9265, "lng": 67.0643, "keywords": ["fb area", "water pump", "karimabad", "ayesha manzil", "ایف بی ایریا"]},
    {"name": "Ayesha Manzil", "area": "Karachi Central", "lat": 24.9248, "lng": 67.0630, "keywords": ["block 7", "fb area"]},
    {"name": "Karimabad", "area": "Karachi Central", "lat": 24.9154, "lng": 67.0545, "keywords": ["block 3", "fb area"]},
    {"name": "Azizabad", "area": "Karachi Central", "lat": 24.9212, "lng": 67.0602, "keywords": ["block 8", "yaseenabad"]},
    {"name": "Water Pump", "area": "Karachi Central", "lat": 24.9336, "lng": 67.0725, "keywords": ["fb area block 14", "block 16"]},
    {"name": "Sohrab Goth", "area": "Karachi Central", "lat": 24.9465, "lng": 67.0872, "keywords": ["al asif square", "super highway"]},
    {"name": "Buffer Zone", "area": "Karachi Central", "lat": 24.9598, "lng": 67.0542, "keywords": ["sector 15", "nagan chowrangi"]},
    {"name": "North Karachi", "area": "Karachi Central", "lat": 24.9746, "lng": 67.0649, "keywords": ["nagan", "power house", "4k chowrangi", "نارتھ کراچی"]},
    {"name": "New Karachi", "area": "Karachi Central", "lat": 24.9912, "lng": 67.0668, "keywords": ["sindhi hotel", "up more", "نیو کراچی"]},
    {"name": "Shadman Town", "area": "Karachi Central", "lat": 24.9535, "lng": 67.0432, "keywords": ["sector 14", "sakhi hasan"]},
    {"name": "Paposh Nagar", "area": "Karachi Central", "lat": 24.9179, "lng": 67.0285, "keywords": ["nazimabad", "graveyard"]},
    {"name": "Lasbela", "area": "Karachi Central", "lat": 24.8920, "lng": 67.0315, "keywords": ["lasbela chowk", "tin hatti"]},

    # --- Karachi South ---
    {"name": "Garden East", "area": "Karachi South", "lat": 24.8738, "lng": 67.0241, "keywords": ["garden", "zoo", "nishtar road", "گارڈن ایسٹ"]},
    {"name": "Garden West", "area": "Karachi South", "lat": 24.8732, "lng": 67.0155, "keywords": ["shoe market", "garden"]},
    {"name": "Burns Road", "area": "Karachi South", "lat": 24.8568, "lng": 67.0124, "keywords": ["food street", "fresco", "برنس روڈ"]},
    {"name": "Saddar", "area": "Karachi South", "lat": 24.8591, "lng": 67.0189, "keywords": ["empress market", "regal", "zainab market", "صدر"]},
    {"name": "Empress Market", "area": "Karachi South", "lat": 24.8615, "lng": 67.0221, "keywords": ["saddar", "shahrah e iraq"]},
    {"name": "Civil Lines", "area": "Karachi South", "lat": 24.8442, "lng": 67.0281, "keywords": ["frere hall", "club road"]},
    {"name": "Clifton", "area": "Karachi South", "lat": 24.8138, "lng": 67.0300, "keywords": ["seaview", "teen talwar", "do talwar", "bin qasim park", "کلفٹن"]},
    {"name": "Boat Basin", "area": "Karachi South", "lat": 24.8260, "lng": 67.0265, "keywords": ["clifton block 5", "khayaban e saadi"]},
    {"name": "Bath Island", "area": "Karachi South", "lat": 24.8325, "lng": 67.0315, "keywords": ["clifton", "khayaban e iqbal"]},
    {"name": "DHA", "area": "Karachi South", "lat": 24.8058, "lng": 67.0631, "keywords": ["dha phase 1", "dha phase 2", "dha phase 4", "dha phase 5", "dha phase 6", "dha phase 7", "dha phase 8", "bukhari", "ڈی ایچ اے"]},
    {"name": "DHA Phase 6", "area": "Karachi South", "lat": 24.8049, "lng": 67.0644, "keywords": ["bukhari commercial", "itihad", "dha"]},
    {"name": "Gizri", "area": "Karachi South", "lat": 24.8271, "lng": 67.0498, "keywords": ["upper gizri", "lower gizri", "pns shifa"]},
    {"name": "Lyari", "area": "Karachi South", "lat": 24.8693, "lng": 66.9935, "keywords": ["agra taj", "shah beg lane", "baghdadi", "chakiwara", "لیاری"]},
    {"name": "Kharadar", "area": "Karachi South", "lat": 24.8505, "lng": 66.9965, "keywords": ["mithadar", "bolton market", "tower"]},
    {"name": "II Chundrigar Road", "area": "Karachi South", "lat": 24.8475, "lng": 67.0055, "keywords": ["tower", "stock exchange", "merewether"]},

    # --- Karachi West ---
    {"name": "Orangi Town", "area": "Karachi West", "lat": 24.9495, "lng": 66.9927, "keywords": ["sector 11", "qasba", "urdu chowk", "banaras", "اورنگی ٹاؤن"]},
    {"name": "Surjani Town", "area": "Karachi West", "lat": 25.0323, "lng": 67.0617, "keywords": ["sector 7", "4k", "khuda ki basti", "سرجانی ٹاؤن"]},
    {"name": "Manghopir", "area": "Karachi West", "lat": 24.9965, "lng": 67.0225, "keywords": ["pir mangho", "qasba"]},
    {"name": "Banaras", "area": "Karachi West", "lat": 24.9292, "lng": 67.0011, "keywords": ["metroville", "pathan colony"]},

    # --- Korangi ---
    {"name": "Korangi", "area": "Korangi", "lat": 24.8365, "lng": 67.1319, "keywords": ["korangi crossing", "korangi industrial", "sector 15", "sector 36", "کورنگی"]},
    {"name": "Landhi", "area": "Korangi", "lat": 24.8416, "lng": 67.1972, "keywords": ["landhi 4", "landhi 6", "dawood chowrangi", "لانڈھی"]},
    {"name": "Shah Faisal Colony", "area": "Korangi", "lat": 24.8774, "lng": 67.1456, "keywords": ["shah faisal", "drigh road", "شاہ فیصل کالونی"]},
    {"name": "Model Colony", "area": "Korangi", "lat": 24.8965, "lng": 67.1981, "keywords": ["model colony", "sheet 8", "malir"]},
    {"name": "Qayyumabad", "area": "Korangi", "lat": 24.8331, "lng": 67.0868, "keywords": ["korangi road", "jam sadiq"]},
    {"name": "Korangi Crossing", "area": "Korangi", "lat": 24.8285, "lng": 67.1180, "keywords": ["indus hospital", "brooks chowrangi"]},

    # --- Malir ---
    {"name": "Malir", "area": "Malir", "lat": 24.8937, "lng": 67.1966, "keywords": ["malir halt", "malir 15", "kala board", "ملیر"]},
    {"name": "Malir Cantt", "area": "Malir", "lat": 24.9295, "lng": 67.2065, "keywords": ["checkpost 5", "tank chowk", "saadi town"]},
    {"name": "Gulshan-e-Hadeed", "area": "Malir", "lat": 24.8641, "lng": 67.3502, "keywords": ["phase 1", "phase 2", "steel town"]},
    {"name": "Bin Qasim", "area": "Malir", "lat": 24.8120, "lng": 67.3260, "keywords": ["port qasim", "quaidabad", "razzaqabad"]},
    {"name": "Quaidabad", "area": "Malir", "lat": 24.8548, "lng": 67.2192, "keywords": ["landhi", "shah latif"]},
    {"name": "Shah Latif Town", "area": "Malir", "lat": 24.8562, "lng": 67.2690, "keywords": ["sector 17", "sector 20"]},
    {"name": "Gadap Town", "area": "Malir", "lat": 25.0390, "lng": 67.2020, "keywords": ["maymar", "gulshan e maymar"]},
    {"name": "Gulshan-e-Maymar", "area": "Malir", "lat": 25.0045, "lng": 67.1292, "keywords": ["sector z", "ahsanabad", "super highway"]},

    # --- Keamari ---
    {"name": "Keamari", "area": "Keamari", "lat": 24.8195, "lng": 66.9795, "keywords": ["kemari", "karachi port", "manora", "کیماڑی"]},
    {"name": "Baldia Town", "area": "Keamari", "lat": 24.9095, "lng": 66.9532, "keywords": ["ittehad town", "saeedabad", "بلدیہ ٹاؤن"]},
    {"name": "SITE Area", "area": "Keamari", "lat": 24.9022, "lng": 66.9995, "keywords": ["shershah", "habib bank chowrangi", "سائٹ ایریا"]},
    {"name": "Shershah", "area": "Keamari", "lat": 24.8886, "lng": 66.9825, "keywords": ["paracha chowk", "SITE"]},
    {"name": "Hawksbay", "area": "Keamari", "lat": 24.8568, "lng": 66.8632, "keywords": ["maipur", "maripur", "sandspit"]},
    {"name": "Mauripur", "area": "Keamari", "lat": 24.8685, "lng": 66.9325, "keywords": ["maripur", "truck stand"]},
]

# Backward-compatible flat export (existing code/tests may import KARACHI_AREAS)
KARACHI_AREAS: List[Dict[str, object]] = [
    {
        "name": str(loc["name"]),
        "lat": float(loc["lat"]),
        "lng": float(loc["lng"]),
        "district": str(loc["area"]).replace("Karachi ", ""),
        "area": str(loc["area"]),
    }
    for loc in KARACHI_LOCALITIES
]

LOCALITY_LOOKUP: Dict[str, Dict[str, object]] = {
    str(loc["name"]).lower(): loc for loc in KARACHI_LOCALITIES
}


def haversine_meters(lat1: float, lng1: float, lat2: float, lng2: float) -> float:
    """Great-circle distance between two coordinates in meters."""
    r = 6_371_000.0
    phi1 = math.radians(lat1)
    phi2 = math.radians(lat2)
    dphi = math.radians(lat2 - lat1)
    dlambda = math.radians(lng2 - lng1)
    a = math.sin(dphi / 2.0) ** 2 + math.cos(phi1) * math.cos(phi2) * math.sin(dlambda / 2.0) ** 2
    return 2.0 * r * math.atan2(math.sqrt(a), math.sqrt(max(0.0, 1.0 - a)))


def is_within_karachi(lat: float, lng: float) -> bool:
    return (
        KARACHI_BOUNDS["lat_min"] <= lat <= KARACHI_BOUNDS["lat_max"]
        and KARACHI_BOUNDS["lng_min"] <= lng <= KARACHI_BOUNDS["lng_max"]
    )


def normalize_district_name(value: Optional[str]) -> Optional[str]:
    if not value:
        return None
    low = value.strip().lower()
    return _DISTRICT_ALIAS_MAP.get(low)


def lookup_district_for_locality(name: Optional[str]) -> Optional[str]:
    if not name:
        return None
    low = name.strip().lower()
    if low in LOCALITY_LOOKUP:
        return str(LOCALITY_LOOKUP[low]["area"])
    for loc in KARACHI_LOCALITIES:
        if low == str(loc["name"]).lower() or low in [str(k).lower() for k in loc.get("keywords", [])]:
            return str(loc["area"])
    return None


def nearest_karachi_locality(lat: float, lng: float) -> Dict[str, object]:
    return min(KARACHI_LOCALITIES, key=lambda l: haversine_meters(lat, lng, float(l["lat"]), float(l["lng"])))


def nearest_karachi_area(lat: float, lng: float) -> str:
    return str(nearest_karachi_locality(lat, lng)["area"])


def resolve_area_and_locality(
    raw_area: Optional[str],
    raw_locality: Optional[str],
    latitude: Optional[float] = None,
    longitude: Optional[float] = None,
) -> Tuple[str, str]:
    """
    Backward-compatible resolver keeping broad administrative `area` and exact `locality` separate.
    - If both are supplied (`area="Karachi East"`, `locality="Jamshed Road"` or custom `"Bonni Masjid Road"`), preserve both.
    - If only `area` is supplied with a legacy locality name (e.g., `"North Nazimabad"`), move it to `locality`
      and assign its proper broad administrative district (`"Karachi Central"`).
    - If neither is supplied, infer from coordinates.
    """
    clean_area = (raw_area or "").strip()
    clean_locality = (raw_locality or "").strip()

    norm_area = normalize_district_name(clean_area)

    if clean_locality:
        if norm_area:
            return norm_area, clean_locality
        # Area wasn't a standard district name; try mapping locality or area
        inferred = lookup_district_for_locality(clean_locality) or lookup_district_for_locality(clean_area)
        if inferred:
            return inferred, clean_locality
        if clean_area:
            return clean_area, clean_locality
        if latitude is not None and longitude is not None:
            return nearest_karachi_area(latitude, longitude), clean_locality
        return "Karachi East", clean_locality

    # No explicit locality provided -> handle legacy single `area` callers
    if clean_area:
        if norm_area:
            fallback_loc = (
                str(nearest_karachi_locality(latitude, longitude)["name"])
                if latitude is not None and longitude is not None
                else norm_area
            )
            return norm_area, fallback_loc
        mapped_district = lookup_district_for_locality(clean_area)
        if mapped_district:
            return mapped_district, clean_area
        if latitude is not None and longitude is not None:
            return nearest_karachi_area(latitude, longitude), clean_area
        return clean_area, clean_area

    if latitude is not None and longitude is not None:
        nearest = nearest_karachi_locality(latitude, longitude)
        return str(nearest["area"]), str(nearest["name"])

    return "Karachi Central", "North Nazimabad"


def mask_public_coords(lat: float, lng: float) -> Tuple[float, float]:
    """Round coordinates to reduce exact residential pinpoint exposure on public endpoints."""
    decimals = get_settings().PUBLIC_LOCATION_ROUND_DECIMALS
    return round(lat, decimals), round(lng, decimals)


# Simple in-memory cache for reverse geocoding (~11m precision)
_REV_GEO_CACHE: Dict[Tuple[float, float], Tuple[float, Dict[str, object]]] = {}
_REV_GEO_TTL_SECONDS = 3600.0


def reverse_geocode_karachi(lat: float, lng: float) -> Dict[str, object]:
    """
    Reverse geocode coordinates using OpenStreetMap Nominatim with a polite timeout,
    falling back gracefully to the nearest known Karachi locality dataset entry.
    """
    cache_key = (round(lat, 4), round(lng, 4))
    now = time.monotonic()
    cached = _REV_GEO_CACHE.get(cache_key)
    if cached and (now - cached[0]) < _REV_GEO_TTL_SECONDS:
        return cached[1]

    nearest = nearest_karachi_locality(lat, lng)
    dist_m = round(haversine_meters(lat, lng, float(nearest["lat"]), float(nearest["lng"])))
    result: Dict[str, object] = {
        "area": str(nearest["area"]),
        "locality": str(nearest["name"]),
        "suggested_locality": str(nearest["name"]),
        "address_hint": "",
        "distance_to_locality_m": dist_m,
        "source": "local_lookup",
    }

    try:
        resp = httpx.get(
            "https://nominatim.openstreetmap.org/reverse",
            params={"lat": lat, "lon": lng, "format": "jsonv2", "zoom": 17, "addressdetails": 1},
            headers={"User-Agent": "PAANI-ALERT-Karachi-Civic-App/1.0 (CodeStorm Hackathon)"},
            timeout=3.5,
        )
        if resp.status_code == 200:
            data = resp.json()
            addr = data.get("address") or {}
            # Extract most meaningful locality/neighbourhood label
            nom_loc = (
                addr.get("neighbourhood")
                or addr.get("suburb")
                or addr.get("quarter")
                or addr.get("city_district")
                or addr.get("residential")
            )
            road = addr.get("road") or addr.get("pedestrian") or ""
            amenity = addr.get("amenity") or addr.get("landmark") or addr.get("building") or ""
            hint_parts = [p for p in [amenity, road] if p]
            address_hint = ", ".join(hint_parts)

            # Match district from Nominatim or fallback to nearest Karachi locality's district
            nom_district = (
                normalize_district_name(str(addr.get("city_district") or ""))
                or normalize_district_name(str(addr.get("county") or ""))
                or normalize_district_name(str(addr.get("state_district") or ""))
                or lookup_district_for_locality(str(nom_loc) if nom_loc else "")
                or str(nearest["area"])
            )
            result = {
                "area": nom_district,
                "locality": str(nom_loc).strip() if nom_loc else str(nearest["name"]),
                "suggested_locality": str(nearest["name"]) if dist_m < 1800 else (str(nom_loc).strip() if nom_loc else str(nearest["name"])),
                "address_hint": address_hint[:200],
                "display_name": str(data.get("display_name") or "")[:240],
                "distance_to_locality_m": dist_m,
                "source": "nominatim",
            }
    except Exception:
        # Offline / slow network fallback keeps map pinning instant and reliable
        pass

    _REV_GEO_CACHE[cache_key] = (now, result)
    return result
