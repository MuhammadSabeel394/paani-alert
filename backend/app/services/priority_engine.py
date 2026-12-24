from datetime import datetime, timezone
from typing import Dict, Tuple

CATEGORY_BASE_WEIGHT = {
    "broken_pipeline": 90,
    "flooded_street": 85,
    "water_leakage": 65,
    "water_accumulation": 58,
    "other_water_issue": 45,
}

SEVERITY_SCORE = {
    "low": 25,
    "medium": 52,
    "high": 78,
    "critical": 96,
}


def compute_priority_score(
    *,
    ai_urgency_score: int,
    severity_level: str,
    category: str,
    affected_people_estimate: int,
    related_reports_count: int,
    created_at: datetime | None = None,
) -> Tuple[float, Dict[str, object]]:
    """
    Transparent, explainable incident-priority engine (0-100 scale).

    Weights:
      - AI-assessed severity & urgency: 40%
      - Category infrastructure risk:   20%
      - Reported community impact:      20%
      - Nearby related reports cluster: 15%
      - Unresolved age factor:           5%
    """
    ai_component = max(0.0, min(100.0, 0.65 * ai_urgency_score + 0.35 * SEVERITY_SCORE.get(severity_level, 52)))
    category_component = float(CATEGORY_BASE_WEIGHT.get(category, 50))

    # Scale reported impact smoothly (1..500+ affected citizens)
    if affected_people_estimate >= 300:
        impact_component = 100.0
    elif affected_people_estimate >= 150:
        impact_component = 85.0
    elif affected_people_estimate >= 50:
        impact_component = 68.0
    elif affected_people_estimate >= 20:
        impact_component = 50.0
    elif affected_people_estimate >= 5:
        impact_component = 32.0
    else:
        impact_component = 18.0

    # Cluster density bonus
    cluster_component = min(100.0, related_reports_count * 25.0)

    # Unresolved age factor (ramps up to 100 over 72h)
    age_hours = 0.0
    if created_at is not None:
        now = datetime.now(timezone.utc)
        ref = created_at if created_at.tzinfo else created_at.replace(tzinfo=timezone.utc)
        age_hours = max(0.0, (now - ref).total_seconds() / 3600.0)
    age_component = min(100.0, (age_hours / 72.0) * 100.0)

    total = (
        0.40 * ai_component
        + 0.20 * category_component
        + 0.20 * impact_component
        + 0.15 * cluster_component
        + 0.05 * age_component
    )
    total = round(max(0.0, min(100.0, total)), 1)

    if total >= 80:
        tier = "critical"
    elif total >= 62:
        tier = "high"
    elif total >= 40:
        tier = "medium"
    else:
        tier = "low"

    breakdown = {
        "total_score": total,
        "tier": tier,
        "components": {
            "ai_severity_urgency": {"raw": round(ai_component, 1), "weight": 0.40, "weighted": round(0.40 * ai_component, 1)},
            "category_risk": {"raw": round(category_component, 1), "weight": 0.20, "weighted": round(0.20 * category_component, 1)},
            "reported_impact": {"raw": round(impact_component, 1), "weight": 0.20, "weighted": round(0.20 * impact_component, 1)},
            "proximity_cluster": {"raw": round(cluster_component, 1), "weight": 0.15, "weighted": round(0.15 * cluster_component, 1), "related_reports": related_reports_count},
            "age_factor": {"raw": round(age_component, 1), "weight": 0.05, "weighted": round(0.05 * age_component, 1), "age_hours": round(age_hours, 1)},
        },
        "formula_note": (
            "Score = 0.40×AI Urgency + 0.20×Category Risk + 0.20×Reported Impact "
            "+ 0.15×Nearby Cluster + 0.05×Unresolved Age. Transparent heuristic for triage only."
        ),
    }
    return total, breakdown
