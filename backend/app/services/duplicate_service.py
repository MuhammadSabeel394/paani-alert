import math
import re
from collections import Counter
from typing import Dict, List, Optional, Tuple

from sqlalchemy.orm import Session

from app.core.geo import haversine_meters
from app.db.models import Incident, IncidentStatus

STOPWORDS = {
    "the", "and", "for", "with", "that", "this", "from", "near", "here", "there",
    "have", "has", "been", "very", "hai", "hain", "ho", "raha", "rahi", "mein",
    "main", "ka", "ki", "ke", "ko", "se", "par", "pe", "ek", "yahan", "wahan",
}

SYNONYM_MAP = {
    "paani": "water",
    "pani": "water",
    "pipe": "pipeline",
    "paip": "pipeline",
    "burst": "broken",
    "toota": "broken",
    "tooti": "broken",
    "tota": "broken",
    "phat": "broken",
    "sailab": "flood",
    "flooded": "flood",
    "flooding": "flood",
    "waterlogging": "accumulation",
    "jama": "accumulation",
    "khara": "accumulation",
    "standing": "accumulation",
    "road": "street",
    "sarak": "street",
    "leakage": "leak",
    "leaking": "leak",
    "beh": "leak",
}


def _tokenize(text: str) -> Counter:
    words = re.findall(r"[a-z0-9]+", text.lower())
    normalized = []
    for w in words:
        if len(w) <= 1 or w in STOPWORDS:
            continue
        normalized.append(SYNONYM_MAP.get(w, w))
    return Counter(normalized)


def cosine_token_similarity(text_a: str, text_b: str) -> float:
    va = _tokenize(text_a)
    vb = _tokenize(text_b)
    if not va or not vb:
        return 0.0
    common = set(va.keys()) & set(vb.keys())
    num = sum(va[k] * vb[k] for k in common)
    da = math.sqrt(sum(v * v for v in va.values()))
    db = math.sqrt(sum(v * v for v in vb.values()))
    if da == 0 or db == 0:
        return 0.0
    return round(num / (da * db), 3)


def find_potential_duplicates(
    db: Session,
    *,
    latitude: float,
    longitude: float,
    title: str,
    description: str,
    category: str,
    exclude_incident_id: Optional[int] = None,
    max_distance_meters: float = 500.0,
) -> Tuple[List[Dict[str, object]], int]:
    """
    Identify nearby open/recent complaints using geographical proximity and semantic similarity.
    Returns (duplicate_candidates, related_reports_within_1km).
    """
    query = db.query(Incident).filter(Incident.status != IncidentStatus.FIXED.value)
    if exclude_incident_id is not None:
        query = query.filter(Incident.id != exclude_incident_id)
    incidents = query.all()

    candidates: List[Dict[str, object]] = []
    related_within_1km = 0
    new_text = f"{title} {description} {category.replace('_', ' ')}"

    for inc in incidents:
        dist = haversine_meters(latitude, longitude, inc.latitude, inc.longitude)
        if dist <= 1000.0:
            related_within_1km += 1
        if dist > max_distance_meters:
            continue

        inc_text = f"{inc.title} {inc.description} {inc.category.replace('_', ' ')}"
        text_sim = cosine_token_similarity(new_text, inc_text)
        geo_score = max(0.0, 1.0 - (dist / max_distance_meters))
        cat_bonus = 0.15 if inc.category == category else 0.0

        combined = round(min(1.0, 0.45 * geo_score + 0.40 * text_sim + cat_bonus), 3)
        if combined >= 0.42 or (dist <= 120.0 and inc.category == category):
            candidates.append(
                {
                    "incident": inc,
                    "complaint_id": inc.complaint_id,
                    "title": inc.title,
                    "area": inc.area,
                    "category": inc.category,
                    "status": inc.status,
                    "distance_meters": round(dist, 1),
                    "text_similarity": text_sim,
                    "combined_score": combined,
                    "reason": (
                        f"{round(dist)}m away; "
                        f"semantic similarity {int(text_sim * 100)}%"
                        f"{'; matching category' if inc.category == category else ''}"
                    ),
                }
            )

    candidates.sort(key=lambda c: c["combined_score"], reverse=True)
    return candidates[:5], related_within_1km
