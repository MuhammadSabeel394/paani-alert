import json
import logging
import re
import time
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Tuple

from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.db.models import Incident, IncidentCategory, TankerRequest
from app.services.groq_service import (
    chat_with_groq,
    classify_incident_text_with_groq,
    compare_duplicate_with_groq,
    filter_supported_safety_concerns,
    get_groq_health,
    sanitize_text_only_language,
    summarize_with_groq,
)
from app.services.tanker_service import build_queue_positions, get_ordered_active_queue

logger = logging.getLogger(__name__)

# Cached runtime connectivity state so /api/health reports real verified status
_GEMINI_HEALTH_CACHE: Dict[str, Any] = {
    "checked_at": 0.0,
    "live": False,
    "status": "unconfigured",  # "online" | "temporarily_unavailable" | "quota_exceeded" | "timeout" | "error" | "unconfigured"
    "model": None,
    "error": None,
    "error_code": None,
}
_HEALTH_CACHE_TTL_SECONDS = 60.0

_GEMINI_STATUS_LABELS = {
    "online": "Online",
    "live": "Online",
    "temporarily_unavailable": "Temporarily Unavailable",
    "quota_exceeded": "Quota Exceeded",
    "timeout": "Timeout",
    "auth_error": "Auth Error",
    "model_not_found": "Model Unavailable",
    "error": "Temporarily Unavailable",
    "unconfigured": "Not Configured",
}


def _classify_gemini_error(exc: Exception) -> Tuple[str, str]:
    """
    Classify Gemini errors distinctly (429 vs 503 vs timeout vs auth vs 404 vs other)
    and return (error_code, sanitized_message) without ever exposing API keys.
    """
    settings = get_settings()
    raw = f"{type(exc).__name__}: {exc}"
    key = settings.GEMINI_API_KEY.strip()
    if key and key in raw:
        raw = raw.replace(key, "[REDACTED]")
    raw = re.sub(r"(AIza|AQ\.)[A-Za-z0-9_\-\.]{10,}", "[REDACTED_KEY]", raw)
    low = raw.lower()

    if "429" in low or "resource_exhausted" in low or "quota" in low or "rate limit" in low:
        return "quota_exceeded", "Gemini API quota exceeded (HTTP 429). Not retrying automatically."
    if "503" in low or "high demand" in low or "overloaded" in low or "service unavailable" in low or "'status': 'unavailable'" in low:
        return "temporarily_unavailable", "Gemini Vision is temporarily unavailable due to high demand (HTTP 503)."
    if "504" in low or "deadline_exceeded" in low or "timeout" in low or "timed out" in low:
        return "timeout", "Gemini API request timed out (HTTP 504 / Deadline Exceeded)."
    if "401" in low or "403" in low or "api_key_invalid" in low or "permission_denied" in low:
        return "auth_error", "Gemini authentication failed — check GEMINI_API_KEY validity and permissions."
    if "404" in low or "not_found" in low or "no longer available" in low:
        return "model_not_found", f"Configured Gemini model '{settings.GEMINI_MODEL}' is unavailable (HTTP 404)."
    return "api_error", raw[:260]


def _sanitize_error(exc: Exception) -> str:
    return _classify_gemini_error(exc)[1]


def _record_gemini_success(model_name: str) -> None:
    _GEMINI_HEALTH_CACHE.update(
        {
            "checked_at": time.monotonic(),
            "live": True,
            "status": "online",
            "model": model_name,
            "error": None,
            "error_code": None,
        }
    )


def _record_gemini_error(error_msg: str, error_code: str = "error", model_name: Optional[str] = None) -> None:
    mapped_status = error_code if error_code in _GEMINI_STATUS_LABELS else "error"
    _GEMINI_HEALTH_CACHE.update(
        {
            "checked_at": time.monotonic(),
            "live": False,
            "status": mapped_status,
            "model": model_name or get_settings().GEMINI_MODEL,
            "error": error_msg,
            "error_code": error_code,
        }
    )


def _candidate_models() -> List[str]:
    settings = get_settings()
    models = [settings.GEMINI_MODEL.strip()]
    fallback = settings.GEMINI_FALLBACK_MODEL.strip()
    if fallback and fallback not in models:
        models.append(fallback)
    return [m for m in models if m]


def _generate_with_model_fallback(
    client: Any,
    contents: Any,
    config: Any,
) -> Tuple[Any, str]:
    """
    Call Gemini with strict error-aware retry rules:
    - HTTP 429 (quota_exceeded): fail immediately — DO NOT retry repeatedly!
    - HTTP 503 (temporarily_unavailable): retry with exponential backoff up to max 2 retries (1s, 2s).
    - HTTP 404 (model_not_found) or exhausted 503 on primary: try GEMINI_FALLBACK_MODEL once.
    - Timeout / Auth / other: stop cleanly and let caller invoke Groq text fallback.
    Returns (response, actual_model_used).
    """
    settings = get_settings()
    max_503_retries = max(0, min(2, int(getattr(settings, "GEMINI_MAX_503_RETRIES", 2))))
    models = _candidate_models()
    last_exc: Optional[Exception] = None

    for idx, model_name in enumerate(models):
        attempt = 0
        while True:
            try:
                resp = client.models.generate_content(
                    model=model_name,
                    contents=contents,
                    config=config,
                )
                _record_gemini_success(model_name)
                return resp, model_name
            except Exception as exc:
                last_exc = exc
                err_code, err_msg = _classify_gemini_error(exc)
                _record_gemini_error(err_msg, error_code=err_code, model_name=model_name)

                # NEVER retry quota errors (429) — fail fast!
                if err_code == "quota_exceeded":
                    logger.warning("Gemini 429 quota exceeded on '%s' — failing fast without retry.", model_name)
                    raise exc

                # Exponential backoff ONLY for temporary 503 errors (max 2 retries: 1s, 2s)
                if err_code == "temporarily_unavailable" and attempt < max_503_retries:
                    delay = 2 ** attempt  # 1s, 2s
                    attempt += 1
                    logger.warning(
                        "Gemini 503 on '%s' (retry %d/%d after %ss): %s",
                        model_name,
                        attempt,
                        max_503_retries,
                        delay,
                        err_msg,
                    )
                    time.sleep(delay)
                    continue

                # If primary model is missing (404) or temporarily unavailable (503) or timed out (504),
                # try secondary fallback model once before dropping out to Groq text fallback.
                if err_code in ("model_not_found", "temporarily_unavailable", "timeout") and idx < len(models) - 1:
                    logger.warning(
                        "Switching Gemini model from '%s' to '%s' due to %s.",
                        model_name,
                        models[idx + 1],
                        err_code,
                    )
                    break

                raise exc

    assert last_exc is not None
    raise last_exc


def get_gemini_health(force_probe: bool = False) -> Dict[str, Any]:
    """
    Return honest, real-time Gemini Vision + Groq Text AI connectivity status for /api/health.
    Reports gemini_live=True ONLY after an actual successful API call.
    """
    settings = get_settings()
    groq_info = get_groq_health(force_probe=force_probe)

    if not settings.gemini_configured:
        gemini_status = "unconfigured"
        gemini_live = False
        gemini_model = "fallback_heuristic"
        gemini_error = "GEMINI_API_KEY is not configured in the backend .env file."
        gemini_error_code = "unconfigured"
    else:
        now = time.monotonic()
        stale = (now - float(_GEMINI_HEALTH_CACHE["checked_at"])) > _HEALTH_CACHE_TTL_SECONDS
        if force_probe or stale or _GEMINI_HEALTH_CACHE["status"] == "unconfigured":
            client = _get_genai_client()
            if client is None:
                _record_gemini_error("Failed to initialize google-genai SDK client.", error_code="api_error")
            else:
                try:
                    from google.genai import types

                    _resp, used_model = _generate_with_model_fallback(
                        client,
                        contents="Reply with OK",
                        config=types.GenerateContentConfig(temperature=0.0, max_output_tokens=8),
                    )
                    _record_gemini_success(used_model)
                except Exception as exc:
                    err_code, err_msg = _classify_gemini_error(exc)
                    logger.warning("Gemini health probe failed (%s): %s", err_code, err_msg)
                    _record_gemini_error(err_msg, error_code=err_code)

        gemini_status = str(_GEMINI_HEALTH_CACHE["status"])
        gemini_live = bool(_GEMINI_HEALTH_CACHE["live"])
        gemini_model = str(_GEMINI_HEALTH_CACHE["model"] or settings.GEMINI_MODEL)
        gemini_error = _GEMINI_HEALTH_CACHE["error"]
        gemini_error_code = _GEMINI_HEALTH_CACHE.get("error_code")

    if gemini_live:
        active_mode = "Gemini Vision"
    elif groq_info["groq_live"]:
        active_mode = "Groq Text Fallback"
    else:
        active_mode = "Heuristic Fallback"

    return {
        "gemini_configured": settings.gemini_configured,
        "gemini_live": gemini_live,
        "gemini_status": gemini_status,
        "gemini_label": _GEMINI_STATUS_LABELS.get(gemini_status, "Temporarily Unavailable"),
        "gemini_model": gemini_model,
        "gemini_error_code": gemini_error_code,
        "gemini_error": gemini_error,
        **groq_info,
        "active_analysis_mode": active_mode,
    }

VALID_CATEGORIES = [c.value for c in IncidentCategory]
VALID_SEVERITIES = ["low", "medium", "high", "critical"]

CATEGORY_MISMATCH_LABELS = {
    "mismatch_pending": "Category Mismatch — Human Verification Required",
    "ai_confirmed": "AI Category Confirmed by Admin",
    "ai_rejected": "AI Category Rejected — Original Kept",
    "matched": "Categories Match",
    "not_evaluated": "Not Visually Evaluated",
}

_VISION_OVERCLAIM_PATTERNS: List[Tuple[str, str]] = [
    (r"(?<!does not )(?<!cannot )(?<!not )\bproves?\s+(?:that\s+)?(?:the\s+)?cause\b", "does not prove the cause"),
    (r"(?<!cannot )(?<!not )\bconfirms?\s+(?:that\s+)?(?:the\s+)?(?:flooding|water|leak)\s+(?:was|is)\s+caused\s+by\b", "cannot confirm the cause of"),
    (r"\b(?:is|was)\s+definitely\s+caused\s+by\b", "cannot verify whether it was caused by"),
    (r"(?<!cannot )(?<!not )\bproves?\s+(?:that\s+)?(?:the\s+)?(?:water\s+)?depth\s+(?:is|was)\b", "cannot prove exact water depth"),
    (r"\bexact(?:ly)?\s+(?:water\s+)?depth\s+of\b", "unverified approximate depth of"),
    (r"(?<!cannot )(?<!not )\bproves?\s+(?:the\s+)?(?:exact|precise)\s+location\b", "cannot verify the exact location"),
    (r"\bprecisely\s+located\s+at\b", "reported near"),
]

_VISION_LIMITATION_GUARANTEE = (
    "Visual analysis cannot prove the cause of flooding, exact water depth, or precise location — human verification is required."
)


def sanitize_vision_overclaims(text: str) -> str:
    """Prevent visual analysis text from claiming proof of cause, exact water depth, or precise location."""
    out = (text or "").strip()
    if not out:
        return out
    for pattern, repl in _VISION_OVERCLAIM_PATTERNS:
        out = re.sub(pattern, repl, out, flags=re.IGNORECASE)
    return re.sub(r"\s{2,}", " ", out).strip()


def evaluate_category_mismatch(
    citizen_category: Optional[str],
    ai_detected_category: Optional[str],
    vision_available: bool,
    ai_source: str = "gemini",
) -> Tuple[bool, str, str]:
    """
    Compare citizen-selected category against Gemini Vision's detected visual category.
    Only flags a visual category mismatch when a vision model actually inspected media.
    """
    if not citizen_category or not ai_detected_category or not vision_available or ai_source != "gemini":
        return False, "not_evaluated", CATEGORY_MISMATCH_LABELS["not_evaluated"]
    cit = citizen_category.strip().lower()
    ai_c = ai_detected_category.strip().lower()
    if cit != ai_c:
        return True, "mismatch_pending", CATEGORY_MISMATCH_LABELS["mismatch_pending"]
    return False, "matched", CATEGORY_MISMATCH_LABELS["matched"]

# --- Structured Output Schema for Multimodal Analysis ---


class GeminiIncidentAnalysisSchema(BaseModel):
    water_problem_detected: bool = Field(
        description="Whether a visible water-related issue (leak, flooding, standing water, broken pipe, overflowing drain) is actually visible."
    )
    detected_category: str = Field(
        description="One of: water_leakage, flooded_street, water_accumulation, broken_pipeline, other_water_issue"
    )
    subcategory: str = Field(
        description="Short specific subcategory, e.g., roadside_pipe_burst, overflowing_drain, rainwater_pooling, active_seepage, valve_leak, submerged_road, stagnant_water"
    )
    severity_category: str = Field(description="One of: low, medium, high, critical")
    urgency_score: int = Field(ge=0, le=100, description="0-100 urgency estimate combining visual media and description.")
    confidence_estimate: float = Field(ge=0.0, le=1.0, description="0.0-1.0 confidence in visual classification.")
    visible_observations: List[str] = Field(
        description="Concrete facts directly visible in the uploaded photo(s) or video frame(s) only (never invent unseen details)."
    )
    safety_concerns: List[str] = Field(
        description="Potential safety hazards visible or implied (electrical poles, open manholes, traffic, slip risk)."
    )
    explanation: str = Field(description="Concise 1-3 sentence explanation in simple English of what is visible.")
    urgency_reasoning: str = Field(description="Why this urgency score was assigned.")
    recommended_action: str = Field(description="Practical recommended next step for municipal teams or citizens.")
    limitations_note: str = Field(
        description="Explicit note on what cannot be reliably determined from these photos or selected video frames alone."
    )


class GeminiDuplicateCheckSchema(BaseModel):
    likely_duplicate: bool
    confidence: float = Field(ge=0.0, le=1.0)
    explanation: str


class GeminiSummarySchema(BaseModel):
    summary_text: str
    key_recommendations: List[str]


def _get_genai_client():
    settings = get_settings()
    if not settings.gemini_configured:
        return None
    try:
        from google import genai
        from google.genai import types

        timeout_ms = max(5000, int(settings.GEMINI_TIMEOUT_SECONDS * 1000))
        return genai.Client(
            api_key=settings.GEMINI_API_KEY.strip(),
            http_options=types.HttpOptions(timeout=timeout_ms),
        )
    except Exception as exc:
        logger.warning("Could not initialize google-genai client: %s", _sanitize_error(exc))
        return None


def _normalize_category(val: str, fallback: str = "other_water_issue") -> str:
    v = (val or "").strip().lower().replace(" ", "_")
    if v in VALID_CATEGORIES:
        return v
    if "pipe" in v or "burst" in v:
        return "broken_pipeline"
    if "flood" in v or "submerg" in v:
        return "flooded_street"
    if "accum" in v or "pool" in v or "puddle" in v or "log" in v or "standing" in v:
        return "water_accumulation"
    if "leak" in v or "drip" in v or "seep" in v:
        return "water_leakage"
    return fallback if fallback in VALID_CATEGORIES else "other_water_issue"


def _normalize_severity(val: str, urgency_score: int) -> str:
    v = (val or "").strip().lower()
    if v in VALID_SEVERITIES:
        return v
    if urgency_score >= 82:
        return "critical"
    if urgency_score >= 62:
        return "high"
    if urgency_score >= 38:
        return "medium"
    return "low"


def detect_language(text: str) -> str:
    """Detect English, Urdu script, or Roman Urdu from message content."""
    if re.search(r"[\u0600-\u06FF]", text):
        return "ur"
    roman_urdu_tokens = {
        "pani", "paani", "hai", "hain", "ho", "raha", "rahi", "mera", "meri", "mere",
        "kya", "mein", "main", "yahan", "wahan", "jama", "toota", "tooti", "nahi",
        "nahin", "chahiye", "kab", "kahan", "gali", "sarak", "masla", "shikayat",
        "barish", "batao", "bataen", "shukriya", "tanker", "madad", "status", "karachi",
        "qareeb", "paas", "masjid", "beh", "phat", "khara", "ka", "ki", "ke",
    }
    words = set(re.findall(r"[a-z]+", text.lower()))
    hits = len(words & (roman_urdu_tokens - {"status", "tanker", "karachi"}))
    if hits >= 2 or (hits >= 1 and any(k in words for k in ("pani", "paani", "hai", "meri", "mera", "yahan"))):
        return "roman_ur"
    return "en"


def _heuristic_incident_analysis(
    description: str,
    selected_category: Optional[str],
    has_image: bool,
    image_bytes: Optional[bytes],
    area: Optional[str] = None,
    error_detail: Optional[str] = None,
    is_key_configured: bool = False,
    *,
    analysis_mode: str = "image",
    frames_count: int = 0,
    video_duration_seconds: Optional[float] = None,
    error_code: Optional[str] = None,
) -> Dict[str, Any]:
    """
    Honest, deterministic fallback used ONLY when both Gemini Vision and Groq Text AI
    are unavailable or unconfigured.
    Safety rules:
    - NEVER confirms `broken_pipeline` from text description alone.
    - NEVER invents visual evidence (observed_evidence is strictly empty []).
    - NEVER presents heuristic scores as validated AI confidence (`confidence_estimate=None`, `confidence_is_validated=False`).
    """
    text = (description or "").lower()
    detected = _normalize_category(selected_category or "", fallback="other_water_issue")

    # SAFETY: Never confirm `broken_pipeline` based solely on citizen text description!
    if any(k in text for k in ["burst", "broken pipe", "pipeline", "toota", "tooti", "phat", "gush"]):
        detected = "water_leakage"
        subcategory = "suspected_pipe_leak_unverified"
        urgency = 70
        inferences = [
            "Text mentions a possible pipe leak or break; kept as unverified 'water leakage' until human/visual inspection confirms a broken pipeline."
        ]
        safety = filter_supported_safety_concerns(
            ["Unverified — no visual or on-site inspection performed. Verify local safety risks on arrival."],
            description,
        )
    elif any(k in text for k in ["flood", "submerg", "waist", "knee", "sailab", "doob", "underpass"]):
        detected = "flooded_street"
        subcategory = "reported_street_flooding_unverified"
        urgency = 74
        inferences = ["Text describes flooding; actual depth and hazards cannot be verified without visual/field inspection."]
        safety = filter_supported_safety_concerns(
            ["Unverified flooding report — actual conditions and safety risks must be confirmed on-site."],
            description,
        )
    elif any(k in text for k in ["leak", "dripping", "seep", "beh raha", "beh rahi"]):
        detected = "water_leakage"
        subcategory = "reported_water_leak_unverified"
        urgency = 55
        inferences = ["Text keyword suggests possible surface water leakage; unverified without image inspection."]
        safety = filter_supported_safety_concerns(
            ["Unverified leak report — on-site inspection required to assess any local safety risks."],
            description,
        )
    elif any(k in text for k in ["jama", "standing", "accumulat", "puddle", "waterlog", "khara"]):
        detected = "water_accumulation"
        subcategory = "reported_standing_water_unverified"
        urgency = 52
        inferences = ["Text keyword suggests possible standing water; severity unverified without visual/field inspection."]
        safety = filter_supported_safety_concerns(
            ["Unverified standing-water report — on-site inspection required to assess any local safety risks."],
            description,
        )
    else:
        subcategory = "unverified_text_report"
        urgency = 45
        inferences = ["No strong category keywords detected; manual triage required."]
        safety = ["No specific hazards can be confirmed from text alone. On-site inspection is required to assess local safety risks."]

    if any(k in text for k in ["hospital", "school", "electric", "spark", "wire", "emergency", "child", "main road"]):
        urgency = min(82, urgency + 8)
        safety.insert(0, "Elevated public safety context mentioned by citizen — verify urgently")

    # Never assign 'critical' severity from heuristic text alone without admin confirmation
    severity = "high" if urgency >= 68 else ("medium" if urgency >= 42 else "low")

    area_phrase = f" in {area}" if area else ""
    if is_key_configured and error_detail:
        explanation = (
            f"Heuristic text-only triage (no AI provider available) flags this as suspected "
            f"{detected.replace('_', ' ')}{area_phrase} (urgency estimate {urgency}/100). "
            f"Vision analysis unavailable: {error_detail}"
        )
        limitations = (
            f"Neither Gemini Vision nor Groq Text AI completed analysis. No image/video pixels were inspected. Reason: {error_detail}"
        )
        fallback_reason = "all_providers_failed"
        analysis_status = "failed"
    else:
        explanation = (
            f"Heuristic text-only triage flags this as suspected {detected.replace('_', ' ')}{area_phrase} "
            f"(urgency estimate {urgency}/100). Configure GEMINI_API_KEY (vision) and/or GROQ_API_KEY (text fallback) for live AI analysis."
        )
        limitations = (
            "Heuristic fallback cannot inspect pixels inside uploaded media. Human/admin verification is required before confirming severity or dispatch."
        )
        fallback_reason = "providers_unconfigured"
        analysis_status = "partial"

    return {
        "ai_source": "fallback_heuristic",
        "provider_label": "Heuristic Fallback",
        "model_name": "rule-based-fallback-v1",
        "analysis_mode": analysis_mode,
        "analysis_status": analysis_status,
        "vision_available": False,
        "vision_status": "unavailable" if has_image else "not_applicable",
        "visual_inspection_status": "Not performed",
        "visually_verified": False,
        "subcategory": subcategory,
        "frames_analyzed": frames_count if frames_count > 0 else None,
        "video_duration_seconds": video_duration_seconds,
        "water_problem_detected": False if has_image else bool(len(text.strip()) > 3),
        "detected_category": detected,
        "severity_category": severity,
        "urgency_score": urgency,
        "confidence_estimate": None,
        "confidence_is_validated": False,
        "confidence_note": "No validated AI confidence — heuristic keyword estimate only.",
        "observed_evidence": [],  # Strictly empty: no vision model succeeded!
        "user_reported_context": description.strip(),
        "ai_inferences": inferences,
        "visible_observations": [],
        "safety_concerns": safety,
        "explanation": explanation,
        "urgency_reasoning": (
            f"Rule-based urgency estimate derived from text keywords only ({detected.replace('_', ' ')}). "
            "Not a validated AI confidence score and requires admin verification before dispatch."
        ),
        "recommended_action": (
            "Human verification required: assign an administrator or field inspector to inspect the uploaded media and verify on-site conditions before dispatch."
        ),
        "limitations_note": limitations,
        "human_verification_required": True,
        "error_code": error_code,
        "error_detail": error_detail if (is_key_configured and error_detail) else None,
        "raw_structured_json": {
            "provider": "fallback_heuristic",
            "fallback_reason": fallback_reason,
            "vision_available": False,
            "vision_status": "unavailable" if has_image else "not_applicable",
            "visual_inspection_status": "Not performed",
            "visually_verified": False,
            "vision_error_code": error_code,
            "error": error_detail,
            "user_reported_context": description.strip(),
            "observed_evidence": [],
            "ai_inferences": inferences,
            "confidence_is_validated": False,
            "human_verification_required": True,
            "category": detected,
            "urgency_score": urgency,
            "analysis_mode": analysis_mode,
            "frames_analyzed": frames_count,
        },
    }


def analyze_incident_with_gemini(
    *,
    image_bytes: Optional[bytes] = None,
    image_mime_type: Optional[str] = None,
    images: Optional[List[Tuple[bytes, str]]] = None,
    video_frames: Optional[List[bytes]] = None,
    video_duration_seconds: Optional[float] = None,
    description: str,
    selected_category: Optional[str] = None,
    area: Optional[str] = None,
    place_name: Optional[str] = None,
) -> Dict[str, Any]:
    """
    Multimodal water problem detection + urgency assessment using the official google-genai SDK.
    Supports single image, multiple images, and representative video frames.
    Never claims the entire video was analyzed when only representative frames were processed.
    Falls back cleanly to honest heuristic mode when GEMINI_API_KEY is missing or the API errors.
    """
    settings = get_settings()

    # Consolidate images list cleanly (preserving legacy single image_bytes callers)
    all_images: List[Tuple[bytes, str]] = []
    if images:
        all_images.extend([(b, m) for b, m in images if b and m])
    elif image_bytes and image_mime_type:
        all_images.append((image_bytes, image_mime_type))

    frames = [f for f in (video_frames or []) if f]
    has_images = len(all_images) > 0
    has_frames = len(frames) > 0

    if has_images and has_frames:
        analysis_mode = "mixed"
    elif has_frames:
        analysis_mode = "video_frames"
    elif has_images:
        analysis_mode = "image"
    else:
        analysis_mode = "text_only"

    has_media = has_images or has_frames
    client = _get_genai_client()
    vision_error_code: Optional[str] = None
    vision_error_msg: Optional[str] = None

    if client is not None:
        try:
            from google.genai import types

            media_desc_parts: List[str] = []
            if has_images:
                media_desc_parts.append(f"{len(all_images)} uploaded photograph(s)")
            if has_frames:
                dur_str = f" (~{video_duration_seconds:.1f}s clip)" if video_duration_seconds else ""
                media_desc_parts.append(
                    f"{len(frames)} representative frame(s) sampled from an uploaded video{dur_str}"
                )
            media_summary = " and ".join(media_desc_parts) if media_desc_parts else "text description only (no media attached)"

            loc_line = area or "Karachi"
            if place_name and place_name.lower() not in loc_line.lower():
                loc_line = f"{place_name}, {loc_line}"

            video_honesty_rule = ""
            if has_frames:
                video_honesty_rule = (
                    f"- IMPORTANT: You are inspecting ONLY {len(frames)} sampled frame(s) from the video, NOT the entire continuous video stream or audio track. "
                    "Explicitly mention in limitations_note that analysis is based on sampled frames only.\n"
                )

            prompt = (
                "You are PAANI ALERT's civic water-infrastructure triage assistant for Karachi, Pakistan.\n"
                f"Media provided: {media_summary}.\n"
                "Analyze all provided visual media and the citizen description carefully.\n"
                "Rules:\n"
                "- Only describe problems visibly supported by the uploaded image(s) or video frame(s). Do NOT invent observations, underground pipe defects, or water quality contamination.\n"
                "- NEVER claim that the image proves the cause of flooding (e.g., burst main vs rain vs drain blockage), exact water depth (inches/cm/feet), or precise geographic location.\n"
                "- Do NOT classify as broken_pipeline unless a broken/ruptured pipe or pressurized stream is actually visible in the media. If a road is heavily covered in water without a visible broken pipe, classify as flooded_street regardless of the citizen-selected category.\n"
                "- Evaluate the visual media independently of the citizen-selected category so mismatches can be flagged for human verification.\n"
                "- Distinguish visual evidence from inferences.\n"
                "- Classify detected_category into EXACTLY one of: water_leakage, flooded_street, water_accumulation, broken_pipeline, other_water_issue.\n"
                "- Provide a concise snake_case subcategory.\n"
                "- Classify severity_category into EXACTLY one of: low, medium, high, critical.\n"
                "- If the media does NOT show a water issue, set water_problem_detected=false and explain honestly.\n"
                "- Write explanation in simple, clear English.\n"
                f"{video_honesty_rule}"
                f"- Citizen description (may be English, Urdu, or Roman Urdu): {description}\n"
                f"- Citizen-selected category: {selected_category or 'not specified'}\n"
                f"- Location: {loc_line}\n"
            )

            contents: List[Any] = [prompt]
            for idx, (img_b, img_m) in enumerate(all_images, start=1):
                contents.append(f"Image {idx}:")
                contents.append(types.Part.from_bytes(data=img_b, mime_type=img_m))
            for idx, frame_b in enumerate(frames, start=1):
                contents.append(f"Sampled Video Frame {idx} of {len(frames)}:")
                contents.append(types.Part.from_bytes(data=frame_b, mime_type="image/jpeg"))

            config = types.GenerateContentConfig(
                response_mime_type="application/json",
                response_schema=GeminiIncidentAnalysisSchema,
                temperature=0.2,
            )
            response, used_model = _generate_with_model_fallback(
                client,
                contents=contents,
                config=config,
            )
            raw_text = (response.text or "").strip()
            parsed = GeminiIncidentAnalysisSchema.model_validate_json(raw_text)

            cat = _normalize_category(parsed.detected_category, fallback=selected_category or "other_water_issue")
            # Extra guardrail: if NO media was attached, never confirm broken_pipeline from text alone
            if not has_media and cat == "broken_pipeline":
                cat = "water_leakage"
            sev = _normalize_severity(parsed.severity_category, parsed.urgency_score)
            lim_note = sanitize_vision_overclaims(parsed.limitations_note.strip())
            if has_frames and "frame" not in lim_note.lower():
                lim_note = (
                    f"Based on {len(frames)} representative frame(s) sampled from the uploaded video (full continuous video/audio not processed). "
                    + lim_note
                )
            if has_media and "cannot prove the cause" not in lim_note.lower():
                lim_note = f"{lim_note} {_VISION_LIMITATION_GUARANTEE}".strip()

            observed = [sanitize_vision_overclaims(str(o)) for o in parsed.visible_observations[:8] if str(o).strip()] if has_media else []
            safe_explanation = sanitize_vision_overclaims(parsed.explanation)
            safe_urgency_reasoning = sanitize_vision_overclaims(parsed.urgency_reasoning)
            inferences = [safe_urgency_reasoning] if safe_urgency_reasoning else []
            mm_flag, mm_status, mm_label = evaluate_category_mismatch(
                selected_category, cat, has_media, "gemini"
            )
            return {
                "ai_source": "gemini",
                "provider_label": "Gemini Vision" if has_media else "Gemini Text",
                "model_name": used_model,
                "analysis_mode": analysis_mode,
                "analysis_status": "succeeded",
                "vision_available": has_media,
                "vision_status": "succeeded" if has_media else "not_applicable",
                "visual_inspection_status": (
                    "Completed on sampled video frames (admin confirmation required)"
                    if has_frames
                    else ("Completed on uploaded media (admin confirmation required)" if has_media else "Not performed")
                ),
                "visually_verified": bool(has_media),
                "subcategory": (parsed.subcategory or "").strip().lower().replace(" ", "_")[:80] or None,
                "frames_analyzed": len(frames) if has_frames else None,
                "video_duration_seconds": video_duration_seconds if has_frames else None,
                "water_problem_detected": parsed.water_problem_detected,
                "citizen_category": selected_category,
                "detected_category": cat,
                "category_mismatch": mm_flag,
                "category_mismatch_status": mm_status,
                "category_mismatch_label": mm_label,
                "severity_category": sev,
                "urgency_score": int(max(0, min(100, parsed.urgency_score))),
                "confidence_estimate": round(max(0.0, min(1.0, parsed.confidence_estimate)), 2),
                "confidence_is_validated": True,
                "confidence_note": (
                    "Model-estimated visual confidence (requires admin verification before dispatch)."
                    if has_media
                    else "Text-model confidence, not visual confidence (no media pixels were inspected)."
                ),
                "observed_evidence": observed,
                "user_reported_context": description.strip(),
                "ai_inferences": inferences,
                "visible_observations": observed,
                "safety_concerns": parsed.safety_concerns[:6],
                "explanation": safe_explanation,
                "urgency_reasoning": safe_urgency_reasoning,
                "recommended_action": parsed.recommended_action,
                "limitations_note": lim_note,
                "human_verification_required": True,
                "error_code": None,
                "error_detail": None,
                "raw_structured_json": {
                    **parsed.model_dump(),
                    "provider": "gemini",
                    "vision_available": has_media,
                    "vision_status": "succeeded" if has_media else "not_applicable",
                    "visual_inspection_status": (
                        "Completed on sampled video frames (admin confirmation required)"
                        if has_frames
                        else ("Completed on uploaded media (admin confirmation required)" if has_media else "Not performed")
                    ),
                    "visually_verified": bool(has_media),
                    "citizen_category": selected_category,
                    "category_mismatch": mm_flag,
                    "category_mismatch_status": mm_status,
                    "category_mismatch_label": mm_label,
                    "observed_evidence": observed,
                    "user_reported_context": description.strip(),
                    "ai_inferences": inferences,
                    "confidence_is_validated": True,
                    "human_verification_required": True,
                    "analysis_mode": analysis_mode,
                    "images_analyzed": len(all_images),
                    "frames_analyzed": len(frames),
                    "video_duration_seconds": video_duration_seconds,
                },
            }
        except Exception as exc:
            vision_error_code, vision_error_msg = _classify_gemini_error(exc)
            _record_gemini_error(vision_error_msg, error_code=vision_error_code)
            logger.warning("Gemini analysis failed (%s): %s — trying Groq text-only fallback.", vision_error_code, vision_error_msg)
    else:
        vision_error_code = "unconfigured"
        vision_error_msg = "GEMINI_API_KEY is not configured in backend .env."

    # TIER 2: Groq Text-Only Fallback (NEVER receives image bytes or video frames!)
    groq_res = classify_incident_text_with_groq(
        description=description,
        selected_category=selected_category,
        area=area,
        place_name=place_name,
        has_media=has_media,
        vision_error_detail=vision_error_msg,
        vision_error_code=vision_error_code,
        analysis_mode=analysis_mode,
        frames_count=len(frames),
        video_duration_seconds=video_duration_seconds,
    )
    if groq_res is not None:
        return groq_res

    # TIER 3: Honest Heuristic Fallback (no validated AI confidence, no visual evidence)
    return _heuristic_incident_analysis(
        description,
        selected_category,
        has_media,
        all_images[0][0] if all_images else None,
        area,
        error_detail=vision_error_msg,
        is_key_configured=settings.gemini_configured,
        analysis_mode=analysis_mode,
        frames_count=len(frames),
        video_duration_seconds=video_duration_seconds,
        error_code=vision_error_code,
    )


def compare_duplicate_with_gemini(
    new_desc: str,
    new_cat: str,
    existing_title: str,
    existing_desc: str,
    existing_cat: str,
    distance_meters: float,
) -> Optional[Dict[str, Any]]:
    """Optional Gemini semantic comparison with Groq text fallback; never overrides app guardrails."""
    prompt = (
        "Compare these two Karachi water complaints (English, Urdu, or Roman Urdu). "
        "Judge whether they likely describe the same physical water incident.\n"
        f"Distance between pins: {distance_meters:.0f} meters.\n"
        f"Complaint A (new): [{new_cat}] {new_desc}\n"
        f"Complaint B (existing): [{existing_cat}] {existing_title} — {existing_desc}\n"
    )
    client = _get_genai_client()
    if client is not None:
        try:
            from google.genai import types

            resp, _used_model = _generate_with_model_fallback(
                client,
                contents=prompt,
                config=types.GenerateContentConfig(
                    response_mime_type="application/json",
                    response_schema=GeminiDuplicateCheckSchema,
                    temperature=0.1,
                ),
            )
            parsed = GeminiDuplicateCheckSchema.model_validate_json((resp.text or "").strip())
            return parsed.model_dump()
        except Exception as exc:
            logger.warning("Gemini duplicate comparison failed, trying Groq: %s", _sanitize_error(exc))

    return compare_duplicate_with_groq(prompt)


def generate_admin_summary(db: Session, incidents: List[Incident]) -> Dict[str, Any]:
    """Generate concise operational summaries strictly from actual database records."""
    settings = get_settings()
    now = datetime.now(timezone.utc)

    area_counts: Dict[str, Dict[str, int]] = {}
    cat_counts: Dict[str, int] = {}
    for inc in incidents:
        entry = area_counts.setdefault(inc.area, {"total": 0, "new": 0, "in_progress": 0, "fixed": 0})
        entry["total"] += 1
        entry[inc.status] = entry.get(inc.status, 0) + 1
        cat_counts[inc.category] = cat_counts.get(inc.category, 0) + 1

    hotspots = sorted(
        [{"area": k, **v} for k, v in area_counts.items()],
        key=lambda x: (x["new"] + x["in_progress"], x["total"]),
        reverse=True,
    )[:5]

    if not incidents:
        return {
            "ai_source": "fallback_heuristic",
            "model_name": "db-aggregation",
            "incident_count_analyzed": 0,
            "summary_text": "No incident records are currently present in the database.",
            "hotspots": [],
            "key_recommendations": ["Submit or seed Karachi incident reports to generate operational summaries."],
            "generated_at": now,
        }

    open_total = sum(1 for i in incidents if i.status != "fixed")
    fixed_total = sum(1 for i in incidents if i.status == "fixed")
    high_urgent = sum(1 for i in incidents if i.status != "fixed" and i.urgency_level in ("high", "critical"))
    dup_count = sum(1 for i in incidents if i.possible_duplicate_of)

    compact_records = [
        f"{i.complaint_id} | {i.area} | {i.category} | {i.status} | {i.urgency_level} | dup={bool(i.possible_duplicate_of)}"
        for i in incidents[:45]
    ]

    summary_prompt = (
        "You are an incident operations analyst for PAANI ALERT Karachi.\n"
        "Write a concise, factual summary (3-4 sentences) and 3 concrete action items STRICTLY from these database records. "
        "Do not invent external facts, weather forecasts, or numbers.\n"
        f"Totals: total={len(incidents)}, open={open_total}, fixed={fixed_total}, high_or_critical_open={high_urgent}, duplicate_warnings={dup_count}.\n"
        f"Top hotspots: {json.dumps(hotspots)}\n"
        f"Category counts: {json.dumps(cat_counts)}\n"
        "Records:\n" + "\n".join(compact_records)
    )

    client = _get_genai_client()
    if client is not None:
        try:
            from google.genai import types

            resp, used_model = _generate_with_model_fallback(
                client,
                contents=summary_prompt,
                config=types.GenerateContentConfig(
                    response_mime_type="application/json",
                    response_schema=GeminiSummarySchema,
                    temperature=0.2,
                ),
            )
            parsed = GeminiSummarySchema.model_validate_json((resp.text or "").strip())
            return {
                "ai_source": "gemini",
                "provider_label": "Gemini Vision",
                "model_name": used_model,
                "incident_count_analyzed": len(incidents),
                "summary_text": parsed.summary_text,
                "hotspots": hotspots,
                "key_recommendations": parsed.key_recommendations[:5],
                "generated_at": now,
            }
        except Exception as exc:
            logger.warning("Gemini summary failed, trying Groq fallback: %s", _sanitize_error(exc))

    # Tier 2: Groq text-only summary fallback
    groq_sum = summarize_with_groq(summary_prompt)
    if groq_sum is not None:
        return {
            "ai_source": groq_sum["ai_source"],
            "provider_label": groq_sum["provider_label"],
            "model_name": groq_sum["model_name"],
            "incident_count_analyzed": len(incidents),
            "summary_text": groq_sum["summary_text"],
            "hotspots": hotspots,
            "key_recommendations": groq_sum["key_recommendations"],
            "generated_at": now,
        }

    top_area_str = (
        f"{hotspots[0]['area']} ({hotspots[0]['new'] + hotspots[0]['in_progress']} active of {hotspots[0]['total']})"
        if hotspots
        else "multiple areas"
    )
    top_cat = max(cat_counts.items(), key=lambda x: x[1])[0].replace("_", " ")
    summary_text = (
        f"Database contains {len(incidents)} recorded complaints ({open_total} open, {fixed_total} fixed), "
        f"including {high_urgent} open high/critical-urgency items. "
        f"Highest active concentration is in {top_area_str}, with {top_cat} as the most frequently reported category."
    )
    recs = []
    if high_urgent > 0:
        recs.append(f"Prioritize on-site verification for the {high_urgent} open high/critical-urgency reports.")
    if hotspots:
        recs.append(f"Coordinate field inspection cluster in {hotspots[0]['area']} to address multiple nearby complaints.")
    if dup_count > 0:
        recs.append(f"Review {dup_count} flagged duplicate warning(s) to consolidate crew dispatch.")
    if not recs:
        recs.append("All recorded incidents are currently stable; continue routine queue monitoring.")

    return {
        "ai_source": "fallback_heuristic",
        "provider_label": "Heuristic Fallback",
        "model_name": "db-aggregation-v1",
        "incident_count_analyzed": len(incidents),
        "summary_text": summary_text,
        "hotspots": hotspots,
        "key_recommendations": recs,
        "generated_at": now,
    }


# --- Controlled Read-Only Backend Tools for Citizen Assistant ---


def tool_lookup_complaint(db: Session, complaint_id: str) -> Dict[str, Any]:
    cid = complaint_id.strip().upper()
    inc = db.query(Incident).filter(Incident.complaint_id == cid).first()
    if not inc:
        return {"found": False, "complaint_id": cid, "message": f"No complaint found with ID {cid}."}
    return {
        "found": True,
        "complaint_id": inc.complaint_id,
        "title": inc.title,
        "category": inc.category,
        "status": inc.status,
        "area": inc.area,
        "urgency_level": inc.urgency_level,
        "urgency_score": inc.urgency_score,
        "is_verified": inc.is_verified,
        "admin_notes": inc.admin_notes or "No administrator notes yet.",
        "created_at": inc.created_at.isoformat(),
    }


def tool_lookup_tanker(db: Session, request_id: str) -> Dict[str, Any]:
    rid = request_id.strip().upper()
    req = db.query(TankerRequest).filter(TankerRequest.request_id == rid).first()
    if not req:
        return {"found": False, "request_id": rid, "message": f"No tanker request found with ID {rid}."}
    positions, wait_hours = build_queue_positions(db)
    return {
        "found": True,
        "request_id": req.request_id,
        "area": req.area,
        "quantity_gallons": req.quantity_gallons,
        "status": req.status,
        "queue_position": positions.get(req.id),
        "estimated_wait_hours": wait_hours.get(req.id),
        "assigned_tanker_code": req.assigned_tanker_code,
    }


def tool_search_area_incidents(db: Session, area: str) -> Dict[str, Any]:
    q = area.strip().lower()
    all_incs = db.query(Incident).all()
    matches = [
        i for i in all_incs
        if q in i.area.lower()
        or i.area.lower() in q
        or q in (i.locality or "").lower()
        or (i.locality and i.locality.lower() in q)
        or q in (i.place_name or "").lower()
        or q in (i.address_hint or "").lower()
    ]
    matches.sort(key=lambda i: i.created_at, reverse=True)
    return {
        "area_query": area,
        "total_matches": len(matches),
        "active_count": sum(1 for m in matches if m.status != "fixed"),
        "fixed_count": sum(1 for m in matches if m.status == "fixed"),
        "recent": [
            {
                "complaint_id": m.complaint_id,
                "title": m.title,
                "area": m.area,
                "locality": m.locality or m.area,
                "category": m.category,
                "status": m.status,
                "urgency_level": m.urgency_level,
            }
            for m in matches[:5]
        ],
    }


def tool_tanker_queue_overview(db: Session) -> Dict[str, Any]:
    ordered = get_ordered_active_queue(db)
    return {
        "active_in_queue": len(ordered),
        "queued": sum(1 for r in ordered if r.status == "queued"),
        "approved": sum(1 for r in ordered if r.status == "approved"),
        "dispatched": sum(1 for r in ordered if r.status == "dispatched"),
        "total_gallons_pending": sum(r.quantity_gallons for r in ordered),
    }


def _extract_ids(text: str) -> tuple[Optional[str], Optional[str]]:
    cid_match = re.search(r"\bPA-\d{4}-\d{4,6}\b", text, re.IGNORECASE)
    rid_match = re.search(r"\bTK-\d{4}-\d{4,6}\b", text, re.IGNORECASE)
    return (
        cid_match.group(0).upper() if cid_match else None,
        rid_match.group(0).upper() if rid_match else None,
    )


def _extract_area_from_text(text: str) -> Optional[str]:
    from app.core.geo import KARACHI_DISTRICTS, KARACHI_LOCALITIES

    low = text.lower()
    for loc in sorted(KARACHI_LOCALITIES, key=lambda l: len(str(l["name"])), reverse=True):
        name = str(loc["name"])
        if name.lower() in low:
            return name
    for d in KARACHI_DISTRICTS:
        name = str(d["name"])
        if name.lower() in low:
            return name
    return None


def _draft_report_from_message(text: str, area: Optional[str]) -> Optional[Dict[str, Any]]:
    low = text.lower()
    if any(k in low for k in ["leak", "pipe", "burst", "toota", "tooti", "phat", "flood", "jama", "waterlog", "pani", "paani"]):
        if any(k in low for k in ["status", "track", "check", "tanker", "queue"]):
            return None
        cat = "water_leakage"
        if any(k in low for k in ["burst", "broken", "toota", "tooti", "phat"]):
            cat = "broken_pipeline"
        elif any(k in low for k in ["flood", "sailab", "submerg"]):
            cat = "flooded_street"
        elif any(k in low for k in ["jama", "standing", "accumulat", "waterlog"]):
            cat = "water_accumulation"
        return {
            "category": cat,
            "area": area or "North Nazimabad",
            "description": text.strip(),
        }
    return None


def chat_with_assistant(
    db: Session,
    *,
    message: str,
    history: List[Dict[str, str]],
    preferred_language: str = "auto",
) -> Dict[str, Any]:
    """
    Multilingual citizen assistant (English, Urdu, Roman Urdu) wired to controlled
    read-only backend tools. Never invents complaint records or modifies statuses.
    """
    settings = get_settings()
    lang = detect_language(message) if preferred_language == "auto" else preferred_language
    complaint_id, tanker_id = _extract_ids(message)
    mentioned_area = _extract_area_from_text(message)
    tools_used: List[Dict[str, Any]] = []
    tool_context: Dict[str, Any] = {}
    intent = "general_guidance"
    quick_actions: List[Dict[str, str]] = []
    draft_report = _draft_report_from_message(message, mentioned_area)

    # Execute deterministic read-only lookups for grounded accuracy
    if complaint_id:
        intent = "track_complaint"
        res = tool_lookup_complaint(db, complaint_id)
        tool_context["lookup_complaint"] = res
        tools_used.append(
            {
                "tool_name": "lookup_complaint_by_id",
                "arguments": {"complaint_id": complaint_id},
                "summary": f"Found {complaint_id} ({res['status']})" if res["found"] else f"{complaint_id} not found",
            }
        )
        quick_actions.append({"label": "Open Track Complaint", "to": f"/track?id={complaint_id}"})

    if tanker_id:
        intent = "track_tanker"
        res = tool_lookup_tanker(db, tanker_id)
        tool_context["lookup_tanker"] = res
        tools_used.append(
            {
                "tool_name": "lookup_tanker_request",
                "arguments": {"request_id": tanker_id},
                "summary": f"Found {tanker_id} (status: {res['status']}, pos: {res.get('queue_position')})"
                if res["found"]
                else f"{tanker_id} not found",
            }
        )
        quick_actions.append({"label": "View Tanker Queue", "to": f"/tanker-queue?id={tanker_id}"})

    if mentioned_area and not complaint_id and not tanker_id:
        res = tool_search_area_incidents(db, mentioned_area)
        tool_context["area_incidents"] = res
        tools_used.append(
            {
                "tool_name": "search_area_incidents",
                "arguments": {"area": mentioned_area},
                "summary": f"{res['active_count']} active, {res['fixed_count']} fixed in {mentioned_area}",
            }
        )
        quick_actions.append({"label": f"View {mentioned_area} on Map", "to": f"/map?area={mentioned_area}"})

    if any(k in message.lower() for k in ["tanker", "queue", "paani gari", "water delivery"]):
        if intent == "general_guidance":
            intent = "tanker_guidance"
        q_res = tool_tanker_queue_overview(db)
        tool_context["tanker_queue"] = q_res
        tools_used.append(
            {
                "tool_name": "get_tanker_queue_overview",
                "arguments": {},
                "summary": f"{q_res['active_in_queue']} active tanker requests",
            }
        )
        quick_actions.append({"label": "Request Water Tanker", "to": "/request-tanker"})

    if draft_report and intent == "general_guidance":
        intent = "report_water_issue"
        quick_actions.insert(0, {"label": "Submit Photo Report", "to": "/report"})

    if not quick_actions:
        quick_actions = [
            {"label": "Report Water Problem", "to": "/report"},
            {"label": "Karachi Incident Map", "to": "/map"},
            {"label": "Request Tanker", "to": "/request-tanker"},
        ]

    lang_instruction = {
        "ur": "Respond politely in Urdu script (اردو).",
        "roman_ur": "Respond politely in clear Roman Urdu (matching the citizen's style).",
        "en": "Respond clearly and concisely in English.",
    }.get(lang, "Respond in the same language as the user (English, Urdu, or Roman Urdu).")

    history_text = "\n".join(f"{t['role'].upper()}: {t['content']}" for t in history[-6:])
    system_prompt = (
        "You are PAANI ALERT Assistant, an official-style civic support AI for Karachi water reporting and tanker requests.\n"
        f"{lang_instruction}\n"
        "STRICT GROUNDING RULES:\n"
        "- Use ONLY the verified database tool outputs below when stating complaint statuses, queue positions, or area counts.\n"
        "- NEVER invent complaint IDs, tanker IDs, phone numbers, or ETAs.\n"
        "- You CANNOT modify complaint statuses or create bookings directly; guide the user to the appropriate form/page.\n"
        "- Clearly distinguish AI guidance from verified emergency dispatch information.\n"
        "- Keep responses helpful, structured, and concise (max ~140 words).\n"
        f"\nVERIFIED TOOL RESULTS (READ-ONLY):\n{json.dumps(tool_context, ensure_ascii=False)}\n"
        + (f"\nCONVERSATION HISTORY:\n{history_text}\n" if history_text else "")
        + f"\nUSER MESSAGE:\n{message}"
    )

    chat_error: Optional[str] = None
    client = _get_genai_client()
    if client is not None:
        try:
            from google.genai import types

            resp, used_model = _generate_with_model_fallback(
                client,
                contents=system_prompt,
                config=types.GenerateContentConfig(temperature=0.3),
            )
            reply = (resp.text or "").strip()
            if reply:
                return {
                    "reply": reply,
                    "detected_language": lang,
                    "ai_source": "gemini",
                    "provider_label": "Gemini Vision",
                    "model_name": used_model,
                    "intent": intent,
                    "tools_used": tools_used,
                    "suggested_draft_report": draft_report,
                    "quick_actions": quick_actions,
                    "error_detail": None,
                }
        except Exception as exc:
            chat_error = _sanitize_error(exc)
            logger.warning("Gemini assistant failed, trying Groq fallback: %s", chat_error)

    # Tier 2: Groq multilingual text fallback
    groq_chat = chat_with_groq(system_prompt, message)
    if groq_chat is not None:
        return {
            "reply": groq_chat["reply"],
            "detected_language": lang,
            "ai_source": groq_chat["ai_source"],
            "provider_label": groq_chat["provider_label"],
            "model_name": groq_chat["model_name"],
            "intent": intent,
            "tools_used": tools_used,
            "suggested_draft_report": draft_report,
            "quick_actions": quick_actions,
            "error_detail": chat_error,
        }

    # Tier 3: Honest grounded heuristic router reply (uses real DB tool results!)
    reply = _build_grounded_fallback_reply(lang, intent, tool_context, mentioned_area, draft_report, message)
    return {
        "reply": reply,
        "detected_language": lang,
        "ai_source": "fallback_heuristic",
        "provider_label": "Heuristic Fallback",
        "model_name": "grounded-router-fallback-v1",
        "intent": intent,
        "tools_used": tools_used,
        "suggested_draft_report": draft_report,
        "quick_actions": quick_actions,
        "error_detail": chat_error,
    }


def _build_grounded_fallback_reply(
    lang: str,
    intent: str,
    ctx: Dict[str, Any],
    area: Optional[str],
    draft: Optional[Dict[str, Any]],
    raw_msg: str,
) -> str:
    if "lookup_complaint" in ctx:
        c = ctx["lookup_complaint"]
        if not c["found"]:
            if lang == "roman_ur":
                return f"Database mein ID `{c['complaint_id']}` ki koi complaint nahi mili. Baraye meherbani sahi ID dobara check karein (maslan `PA-2026-1001`)."
            if lang == "ur":
                return f"ڈیٹابیس میں شکایت نمبر `{c['complaint_id']}` موجود نہیں ملا۔ براہِ کرم درست نمبر دوبارہ چیک کریں۔"
            return f"No complaint with ID `{c['complaint_id']}` was found in the database. Please double-check the ID format (e.g., `PA-2026-1001`)."
        if lang == "roman_ur":
            return (
                f"Complaint **`{c['complaint_id']}`** ({c['area']}) ka current status **`{c['status'].replace('_', ' ').upper()}`** hai.\n"
                f"- Masla: {c['title']}\n- Urgency: {c['urgency_level'].upper()} ({c['urgency_score']}/100)\n"
                f"- Verified: {'Haan' if c['is_verified'] else 'Abhi review mein hai'}\n"
                f"- Admin note: {c['admin_notes']}"
            )
        if lang == "ur":
            return (
                f"شکایت **`{c['complaint_id']}`** ({c['area']}) کا موجودہ اسٹیٹس **`{c['status']}`** ہے۔\n"
                f"عنوان: {c['title']} | شدت: {c['urgency_level']} ({c['urgency_score']}/100)"
            )
        return (
            f"Complaint **`{c['complaint_id']}`** in **{c['area']}** is currently **`{c['status'].replace('_', ' ').upper()}`**.\n"
            f"- Title: {c['title']}\n- Urgency: {c['urgency_level'].upper()} ({c['urgency_score']}/100)\n"
            f"- Admin note: {c['admin_notes']}"
        )

    if "lookup_tanker" in ctx:
        t = ctx["lookup_tanker"]
        if not t["found"]:
            return f"No tanker request `{t['request_id']}` found in the database. Please check the ID (e.g., `TK-2026-2001`)."
        pos = t["queue_position"]
        pos_str = f"#{pos} (est. ~{t['estimated_wait_hours']}h)" if pos else "completed/not in active queue"
        if lang == "roman_ur":
            return (
                f"Tanker Request **`{t['request_id']}`** ({t['area']}, {t['quantity_gallons']} gal) ka status **`{t['status'].upper()}`** hai. "
                f"Queue position: **{pos_str}**."
            )
        return (
            f"Tanker Request **`{t['request_id']}`** ({t['area']}, {t['quantity_gallons']} gal) is **`{t['status'].upper()}`**. "
            f"Queue position: **{pos_str}**."
        )

    if "area_incidents" in ctx:
        a = ctx["area_incidents"]
        recent_str = ", ".join(f"{r['complaint_id']} ({r['status']})" for r in a["recent"][:3]) or "none"
        if lang == "roman_ur":
            return (
                f"**{a['area_query']}** mein database ke mutabiq **{a['active_count']} active** aur **{a['fixed_count']} fixed** reports hain. "
                f"Recent IDs: {recent_str}. Agar aap nayi report submit karna chahte hain to Report page par photo aur GPS location attach karein."
            )
        if lang == "ur":
            return (
                f"**{a['area_query']}** میں ڈیٹابیس کے مطابق **{a['active_count']} فعال** اور **{a['fixed_count']} حل شدہ** شکایات درج ہیں۔ "
                f"حالیہ نمبرز: {recent_str}۔"
            )
        return (
            f"Database records for **{a['area_query']}** show **{a['active_count']} active** and **{a['fixed_count']} fixed** incidents. "
            f"Recent: {recent_str}. Use the Report page to submit a new photo with GPS/map location."
        )

    if "tanker_queue" in ctx:
        q = ctx["tanker_queue"]
        if lang == "roman_ur":
            return (
                f"Filhal water tanker queue mein **{q['active_in_queue']} active requests** hain "
                f"({q['queued']} queued, {q['approved']} approved, {q['dispatched']} dispatched; total {q['total_gallons_pending']:,} gallons). "
                "Naya tanker request karne ke liye **Request Tanker** page kholen."
            )
        return (
            f"There are currently **{q['active_in_queue']} active tanker requests** in the queue "
            f"({q['queued']} queued, {q['approved']} approved, {q['dispatched']} dispatched; {q['total_gallons_pending']:,} gallons pending). "
            "Open **Request Tanker** to submit a new request and get a live queue position."
        )

    if draft:
        cat_label = draft["category"].replace("_", " ")
        if lang == "roman_ur":
            return (
                f"Main ne aap ka report draft samajh liya hai (**{cat_label}** — {draft['area']}). "
                "Official complaint submit karne ke liye **Report Water Problem** page par photo upload karein aur map par exact location pin karein. "
                "Submit karne ke baad aap ko unique Complaint ID milegi."
            )
        if lang == "ur":
            return (
                f"میں نے آپ کی شکایت کا خاکہ تیار کر لیا ہے (**{cat_label}** — {draft['area']})۔ "
                "براہِ کرم **Report Water Problem** صفحے پر جا کر تصویر اور نقشے پر مقام شامل کریں تاکہ آپ کو شکایت نمبر مل سکے۔"
            )
        return (
            f"I prepared a draft for **{cat_label}** in **{draft['area']}**. "
            "To submit it officially, open **Report Water Problem**, attach a photo, confirm the GPS/map pin, and receive your unique Complaint ID."
        )

    if any(k in raw_msg.lower() for k in ["status", "mera", "meri", "track"]):
        if lang == "roman_ur":
            return "Apni complaint ya tanker ka status check karne ke liye apna ID share karein (maslan `PA-2026-1001` ya `TK-2026-2001`). Main database se live status check kar doon ga."
        return "Share your Complaint ID (e.g., `PA-2026-1001`) or Tanker Request ID (e.g., `TK-2026-2001`) and I will look up its live status in the database."

    if lang == "roman_ur":
        return (
            "Assalam-o-Alaikum! Main PAANI ALERT Assistant hoon. Aap English, Urdu ya Roman Urdu mein pooch sakte hain:\n"
            "- *'Yahan pani ki pipe leak ho rahi hai.'*\n"
            "- *'North Nazimabad mein pani jama hai.'*\n"
            "- *'PA-2026-1001 ka status kya hai?'*\n"
            "- *'Tanker queue ka kya haal hai?'*"
        )
    if lang == "ur":
        return (
            "السلام علیکم! میں پانی الرٹ اسسٹنٹ ہوں۔ آپ شکایت درج کرنے، اسٹیٹس معلوم کرنے (مثلاً PA-2026-1001)، یا واٹر ٹینکر کی قطار کے بارے میں پوچھ سکتے ہیں۔"
        )
    return (
        "Hello! I am the PAANI ALERT Assistant. You can message in English, Urdu, or Roman Urdu to:\n"
        "- Draft a water leak, broken pipe, or flooding report\n"
        "- Check a real complaint ID (e.g., `PA-2026-1001`)\n"
        "- Check a tanker request ID (e.g., `TK-2026-2001`) or queue status\n"
        "- Check active incidents in a Karachi area (e.g., *Gulshan-e-Iqbal*, *North Nazimabad*)"
    )
