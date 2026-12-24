import json
import logging
import re
import time
from typing import Any, Dict, List, Optional, Tuple

from pydantic import BaseModel, Field

from app.core.config import get_settings

logger = logging.getLogger(__name__)

# Cached runtime connectivity state for Groq Text AI
_GROQ_HEALTH_CACHE: Dict[str, Any] = {
    "checked_at": 0.0,
    "live": False,
    "status": "unconfigured",  # "online" | "invalid_model" | "invalid_api_key" | "quota_exceeded" | "temporarily_unavailable" | "unconfigured"
    "model": None,
    "error": None,
    "error_code": None,
}
_HEALTH_CACHE_TTL_SECONDS = 120.0

_GROQ_STATUS_LABELS = {
    "online": "Online",
    "invalid_model": "Invalid Model",
    "invalid_api_key": "Invalid API Key",
    "quota_exceeded": "Quota Exceeded",
    "temporarily_unavailable": "Temporarily Unavailable",
    "unavailable": "Unavailable",
    "unconfigured": "Not Configured",
}


def _classify_groq_error(exc: Exception) -> Tuple[str, str]:
    """
    Distinguish invalid model, invalid API key, quota errors, and temporary failures
    without ever exposing GROQ_API_KEY.
    """
    settings = get_settings()
    msg = f"{type(exc).__name__}: {exc}"
    key = settings.GROQ_API_KEY.strip()
    if key and key in msg:
        msg = msg.replace(key, "[REDACTED]")
    msg = re.sub(r"gsk_[A-Za-z0-9_\-]{10,}", "[REDACTED_KEY]", msg)
    low = msg.lower()
    if "404" in low or "model_not_found" in low or "does not exist" in low or "model_decommissioned" in low:
        return "invalid_model", f"Groq model '{settings.GROQ_MODEL}' not found or unavailable (HTTP 404)."
    if "401" in low or "403" in low or "invalid_api_key" in low or "authentication" in low or "unauthorized" in low:
        return "invalid_api_key", "Groq authentication failed — check GROQ_API_KEY in backend .env."
    if "429" in low or "rate_limit" in low or "quota" in low:
        return "quota_exceeded", "Groq API rate limit or quota exceeded (HTTP 429)."
    if "timeout" in low or "timed out" in low:
        return "temporarily_unavailable", "Groq API request timed out."
    if "503" in low or "502" in low or "unavailable" in low or "overloaded" in low:
        return "temporarily_unavailable", "Groq API temporarily unavailable (HTTP 503)."
    return "temporarily_unavailable", msg[:240]


def _sanitize_groq_error(exc: Exception) -> str:
    return _classify_groq_error(exc)[1]


def _record_groq_success(model_name: str) -> None:
    _GROQ_HEALTH_CACHE.update(
        {
            "checked_at": time.monotonic(),
            "live": True,
            "status": "online",
            "model": model_name,
            "error": None,
            "error_code": None,
        }
    )


def _record_groq_error(error_msg: str, error_code: str = "temporarily_unavailable") -> None:
    _GROQ_HEALTH_CACHE.update(
        {
            "checked_at": time.monotonic(),
            "live": False,
            "status": error_code if error_code in _GROQ_STATUS_LABELS else "temporarily_unavailable",
            "model": get_settings().GROQ_MODEL,
            "error": error_msg,
            "error_code": error_code,
        }
    )


def _get_groq_client():
    settings = get_settings()
    if not settings.groq_configured:
        return None
    try:
        from groq import Groq

        return Groq(
            api_key=settings.GROQ_API_KEY.strip(),
            timeout=float(settings.GROQ_TIMEOUT_SECONDS),
        )
    except Exception as exc:
        logger.warning("Could not initialize Groq client: %s", _sanitize_groq_error(exc))
        return None


def get_groq_health(force_probe: bool = False) -> Dict[str, Any]:
    """
    Return honest, real-time Groq Text AI status.
    Verifies API key and model availability via client.models.list() — does NOT generate
    unnecessary AI completion tokens on every dashboard refresh.
    Never claims vision capability for Groq text models.
    """
    settings = get_settings()
    if not settings.groq_configured:
        return {
            "groq_configured": False,
            "groq_live": False,
            "groq_status": "unconfigured",
            "groq_label": "Not Configured",
            "groq_model": settings.GROQ_MODEL,
            "groq_error_code": "unconfigured",
            "groq_error": "GROQ_API_KEY is not configured in backend .env.",
            "groq_vision_capable": False,
        }

    now = time.monotonic()
    stale = (now - float(_GROQ_HEALTH_CACHE["checked_at"])) > _HEALTH_CACHE_TTL_SECONDS
    model_changed = _GROQ_HEALTH_CACHE.get("model") not in (None, settings.GROQ_MODEL)
    if force_probe or stale or model_changed or _GROQ_HEALTH_CACHE["status"] == "unconfigured":
        client = _get_groq_client()
        if client is None:
            _record_groq_error("Failed to initialize Groq Python SDK client.", error_code="temporarily_unavailable")
        else:
            try:
                models_resp = client.models.list()
                available_ids = {m.id for m in (getattr(models_resp, "data", None) or [])}
                if available_ids and settings.GROQ_MODEL not in available_ids:
                    _record_groq_error(
                        f"Configured Groq model '{settings.GROQ_MODEL}' is not available on this account.",
                        error_code="invalid_model",
                    )
                else:
                    _record_groq_success(settings.GROQ_MODEL)
            except Exception as exc:
                err_code, err_msg = _classify_groq_error(exc)
                logger.warning("Groq health probe failed (%s): %s", err_code, err_msg)
                _record_groq_error(err_msg, error_code=err_code)

    status_key = str(_GROQ_HEALTH_CACHE["status"])
    is_live = bool(_GROQ_HEALTH_CACHE["live"])
    return {
        "groq_configured": True,
        "groq_live": is_live,
        "groq_status": status_key,
        "groq_label": _GROQ_STATUS_LABELS.get(status_key, "Unavailable"),
        "groq_model": str(_GROQ_HEALTH_CACHE["model"] or settings.GROQ_MODEL),
        "groq_error_code": _GROQ_HEALTH_CACHE.get("error_code"),
        "groq_error": _GROQ_HEALTH_CACHE["error"],
        "groq_vision_capable": False,
    }


class GroqTextClassificationSchema(BaseModel):
    detected_category: str = Field(
        description="One of: water_leakage, flooded_street, water_accumulation, other_water_issue (do NOT confirm broken_pipeline from text alone)"
    )
    subcategory: str = "unverified_text_report"
    severity_category: str = "medium"
    urgency_score: int = Field(ge=0, le=100, default=50)
    confidence_estimate: float = Field(ge=0.0, le=0.75, default=0.55)
    ai_inferences: List[str] = Field(default_factory=list)
    safety_concerns: List[str] = Field(default_factory=list)
    explanation: str = ""
    urgency_reasoning: str = ""
    recommended_action: str = ""


def _parse_json_object(raw: str) -> Dict[str, Any]:
    text = (raw or "").strip()
    if text.startswith("```"):
        text = re.sub(r"^```(?:json)?\s*", "", text)
        text = re.sub(r"\s*```$", "", text)
    return json.loads(text)


# Phrases a text-only model must NEVER emit because it has not inspected any media.
_VISUAL_PHRASE_PATTERNS: List[Tuple[str, str]] = [
    (r"\bthe\s+(?:image|photo|photograph|picture|video|frame|footage|media)\s+(?:shows|depicts|reveals|indicates|displays|captures|confirms|suggests)\b", "the citizen description reports"),
    (r"\bas\s+(?:seen|shown|observed|visible|depicted)\s+in\s+the\s+(?:image|photo|photograph|picture|video|frame|footage|media)\b", "according to the citizen description"),
    (r"\bobserved\s+in\s+the\s+(?:image|photo|photograph|picture|video|frame|footage|media)\b", "reported in the citizen description"),
    (r"\bvisible\s+in\s+the\s+(?:image|photo|photograph|picture|video|frame|footage|media)\b", "mentioned in the citizen description"),
    (r"\bappears?\s+visually\b", "is described in text"),
    (r"\bvisually\s+(?:verified|confirmed|observed|detected|assessed|shows?|appears?|evident|obvious)\b", "unverified from text alone"),
    (r"\bfrom\s+(?:inspecting|viewing|looking\s+at)\s+the\s+(?:image|photo|photograph|picture|video|frame|footage|media)\b", "from the citizen-provided text alone"),
    (r"\blooks?\s+like\b", "is described as"),
]

# Unstated hazard topics that must NOT be invented when absent from the citizen's text.
# Use word-boundary regexes so substrings like "jam" in "Jamshed" or "tar" in "start" never false-match!
_UNSTATED_HAZARD_RULES: List[Tuple[str, str, str]] = [
    (
        "electrical",
        r"\b(?:electric(?:al|ity)?|wires?|cables?|poles?|transformers?|shocks?|sparks?|short[\s-]?circuits?|electrocution|bijli|live\s+current)\b",
        r"\b(?:electric(?:al|ity)?|wires?|cables?|poles?|transformers?|shocks?|sparks?|short[\s-]?circuits?|electrocution|bijli|current|tar)\b",
    ),
    (
        "structural",
        r"\b(?:structural|collapse[ds]?|foundations?|building\s+damage|wall\s+damage|sinkholes?|cave[\s-]?in|subsidence|road\s+collapse|cracks?|cracking)\b",
        r"\b(?:structural|collapse[ds]?|foundations?|buildings?|walls?|sinkholes?|cave[\s-]?in|subsidence|cracks?|cracking|deewar)\b",
    ),
    (
        "water_depth",
        r"\b(?:waist[\s-]?deep|knee[\s-]?deep|ankle[\s-]?deep|chest[\s-]?deep|depth|deep\s+water|foot\s+deep|feet\s+deep|\d+\s*(?:ft|foot|feet|inch(?:es)?|cm|m|meters?)\s*(?:deep|of\s+water)|submerged)\b",
        r"\b(?:waist|knee|ankle|chest|depth|deep|foot|feet|inch(?:es)?|cm|meters?|ghutn\w*|kamar|doob\w*|submerg\w*)\b",
    ),
    (
        "traffic",
        r"\b(?:traffic|congestion|gridlock|roadblocks?|blocked\s+roads?|commuters?|vehicles?|cars?|motorcycles?|bikes?|accidents?|skid(?:ding)?|slip(?:pery|ping)?|detours?|disrupt(?:s|ed|ing|ion)?\s+traffic)\b",
        r"\b(?:traffic|jams?|jammed|congestion|gridlock|blocked|roadblock|commuters?|vehicles?|cars?|motorcycles?|bikes?|gaari|gari|accidents?|skid|slippery)\b",
    ),
    (
        "contamination_disease",
        r"\b(?:sewage|gutters?|contaminat\w*|mosquitoe?s?|dengue|malaria|bacteria|diseases?|pathogens?|illness|waterborne|stagnant\s+water\s+breeding)\b",
        r"\b(?:sewage|sewers?|gutters?|ganda|dirty|contaminat\w*|mosquitoe?s?|machar|dengue|malaria|diseases?|smell|badbu)\b",
    ),
    (
        "manhole_pothole",
        r"\b(?:manholes?|open\s+drains?|potholes?|gutter\s+lids?|open\s+pits?|uncovered\s+drains?)\b",
        r"\b(?:manholes?|open\s+drains?|potholes?|gutters?|open\s+pits?|gadda)\b",
    ),
]


def _has_unsupported_hazard(text: str, citizen_text: str) -> bool:
    low_item = (text or "").lower()
    low_citizen = (citizen_text or "").lower()
    for _name, claim_pat, citizen_pat in _UNSTATED_HAZARD_RULES:
        if re.search(claim_pat, low_item) and not re.search(citizen_pat, low_citizen):
            return True
    return False


def sanitize_text_only_language(text: str) -> str:
    """Remove any phrasing that implies visual inspection was performed on media."""
    out = (text or "").strip()
    if not out:
        return out
    for pattern, replacement in _VISUAL_PHRASE_PATTERNS:
        out = re.sub(pattern, replacement, out, flags=re.IGNORECASE)
    return re.sub(r"\s{2,}", " ", out).strip()


def filter_supported_safety_concerns(concerns: List[str], citizen_text: str) -> List[str]:
    """
    Drop AI-invented hazard claims (electrical, structural, depth, traffic, contamination,
    manholes/potholes) unless the citizen-provided text actually mentions them.
    """
    kept: List[str] = []
    for raw_item in concerns or []:
        item = sanitize_text_only_language(str(raw_item))
        if not item:
            continue
        if not _has_unsupported_hazard(item, citizen_text) and item not in kept:
            kept.append(item)

    if not kept:
        kept.append(
            "No specific hazards can be confirmed from text alone. On-site inspection is required to assess local safety risks."
        )
    return kept[:5]


def classify_incident_text_with_groq(
    *,
    description: str,
    selected_category: Optional[str],
    area: Optional[str],
    place_name: Optional[str],
    has_media: bool,
    vision_error_detail: Optional[str] = None,
    vision_error_code: Optional[str] = None,
    analysis_mode: str = "text_only",
    frames_count: int = 0,
    video_duration_seconds: Optional[float] = None,
) -> Optional[Dict[str, Any]]:
    """
    Text-only incident triage using Groq (NEVER receives image bytes or claims visual inspection).
    Returns None if Groq is unconfigured or fails so caller can fall back to honest heuristic mode.
    """
    settings = get_settings()
    client = _get_groq_client()
    if client is None:
        return None

    loc_label = ", ".join(p for p in [place_name, area] if p) or "Karachi"
    system_msg = (
        "You are PAANI ALERT's text-only triage fallback assistant for Karachi, Pakistan.\n"
        "CRITICAL SAFETY & HONESTY RULES:\n"
        "- Visual inspection was NOT performed. You have NOT seen any photograph or video pixels.\n"
        "- NEVER use phrases such as 'the image shows', 'the photo shows', 'the video shows', 'appears visually', 'observed in the image', 'visible in the photo', 'visually verified', or 'looks like'.\n"
        "- NEVER invent visual evidence.\n"
        "- NEVER invent electrical hazards, structural damage, water depth, traffic disruption, sewage contamination, mosquito breeding, potholes, or open manholes unless the citizen EXPLICITLY mentions them in the description.\n"
        "- If no hazard is explicitly mentioned in the description, put ONLY a neutral verification statement in safety_concerns (e.g., 'On-site inspection is required to identify any safety risks.').\n"
        "- NEVER confirm 'broken_pipeline' based solely on text — even if the user writes 'pipe burst', 'broken pipeline', or 'toota pipe', classify as 'water_leakage' (with subcategory 'suspected_pipe_leak_unverified') and explicitly state human inspection is required to confirm.\n"
        "- Keep urgency and confidence strictly framed as unverified text-only estimates (do NOT assign 'critical' severity without human verification).\n"
        "- Valid detected_category values: water_leakage, flooded_street, water_accumulation, other_water_issue.\n"
        "- Valid severity_category values: low, medium, high.\n"
        "- Return ONLY valid JSON with keys: detected_category, subcategory, severity_category, urgency_score (0-85 int), confidence_estimate (0.2-0.75 float), ai_inferences (list of strings describing text-only interpretations), safety_concerns (list of strings strictly supported by citizen text, unverified), explanation (simple English attributing claims to the citizen description), urgency_reasoning, recommended_action."
    )
    user_msg = (
        f"Citizen description (English/Urdu/Roman Urdu): {description}\n"
        f"Citizen-selected category: {selected_category or 'unspecified'}\n"
        f"Location: {loc_label}\n"
        f"Media attached (NOT inspected — visual inspection NOT performed): {'yes' if has_media else 'no'}"
    )

    try:
        resp = client.chat.completions.create(
            model=settings.GROQ_MODEL,
            messages=[
                {"role": "system", "content": system_msg},
                {"role": "user", "content": user_msg},
            ],
            response_format={"type": "json_object"},
            temperature=0.1,
            max_tokens=1200,
        )
        raw_content = resp.choices[0].message.content or ""
        data = _parse_json_object(raw_content)
        parsed = GroqTextClassificationSchema.model_validate(data)
        _record_groq_success(settings.GROQ_MODEL)

        # Hard safety guardrails: NEVER allow text-only Groq fallback to confirm broken_pipeline or critical severity
        cat = parsed.detected_category.strip().lower()
        subcat = (parsed.subcategory or "unverified_text_report").strip().lower().replace(" ", "_")
        citizen_low = description.lower()
        mentions_pipe = any(k in citizen_low for k in ["broken pipe", "pipeline", "pipe burst", "burst", "toota", "tooti", "phat"])
        if cat == "broken_pipeline" or (selected_category == "broken_pipeline") or (cat == "water_leakage" and mentions_pipe):
            cat = "water_leakage"
            subcat = "suspected_pipe_leak_unverified"
        if cat not in ("water_leakage", "flooded_street", "water_accumulation", "other_water_issue"):
            cat = "water_leakage" if "leak" in citizen_low or "pipe" in citizen_low else "other_water_issue"

        sev = parsed.severity_category.strip().lower()
        if sev not in ("low", "medium", "high"):
            sev = "high" if parsed.urgency_score >= 65 else "medium"
        urgency = int(max(10, min(85, parsed.urgency_score)))
        conf = round(max(0.2, min(0.75, parsed.confidence_estimate)), 2)

        inferences = [sanitize_text_only_language(str(x)) for x in parsed.ai_inferences[:5] if str(x).strip()]
        inferences_clean = [inf for inf in inferences if not _has_unsupported_hazard(inf, description)]
        if not inferences_clean:
            inferences_clean.append(
                f"Based solely on citizen text, this report is tentatively grouped as '{cat.replace('_', ' ')}' pending human/on-site verification."
            )

        safe_concerns = filter_supported_safety_concerns(parsed.safety_concerns, description)
        safe_explanation = sanitize_text_only_language(parsed.explanation) or (
            f"Citizen text reports a possible {cat.replace('_', ' ')}; visual inspection was not performed, so this remains unverified."
        )
        if _has_unsupported_hazard(safe_explanation, description):
            safe_explanation = (
                f"Citizen text reports a possible {cat.replace('_', ' ')}. Visual inspection was not performed, so actual site conditions remain unverified."
            )
        safe_urgency_reasoning = sanitize_text_only_language(parsed.urgency_reasoning) or (
            "Urgency is estimated and unverified — derived from citizen-provided text only."
        )
        if _has_unsupported_hazard(safe_urgency_reasoning, description):
            safe_urgency_reasoning = (
                "Urgency is estimated and unverified — based solely on the citizen-provided text; actual conditions and hazards must be confirmed on-site."
            )
        safe_recommended = sanitize_text_only_language(parsed.recommended_action) or (
            "Assign an administrator or field inspector to inspect any attached media and verify on-site conditions before dispatch."
        )

        vision_note = (
            "Visual inspection: Not performed. Groq analyzed ONLY the citizen's written text (no image pixels or video frames were inspected). Human verification is required."
            if has_media
            else "Visual inspection: Not performed (no media attached). Groq analyzed ONLY the citizen's written text. Human verification is required."
        )
        if vision_error_detail:
            vision_note = f"{vision_note} Vision failure reason: {vision_error_detail}"

        return {
            "ai_source": "groq_text",
            "provider_label": "Groq Text Fallback",
            "model_name": settings.GROQ_MODEL,
            "analysis_mode": analysis_mode if has_media else "text_only",
            "analysis_status": "partial" if has_media else "succeeded",
            "vision_available": False,
            "vision_status": "unavailable" if has_media else "not_applicable",
            "visual_inspection_status": "Not performed",
            "visually_verified": False,
            "subcategory": subcat[:80],
            "frames_analyzed": frames_count if frames_count > 0 else None,
            "video_duration_seconds": video_duration_seconds,
            "water_problem_detected": True,
            "detected_category": cat,
            "severity_category": sev,
            "urgency_score": urgency,
            "confidence_estimate": conf,
            "confidence_is_validated": True,
            "confidence_note": "Text-model confidence, not visual confidence (no media pixels were inspected).",
            "observed_evidence": [],  # Strictly empty — Groq did NOT inspect any pixels!
            "user_reported_context": description.strip(),
            "ai_inferences": inferences_clean,
            "visible_observations": [],
            "safety_concerns": safe_concerns,
            "explanation": safe_explanation,
            "urgency_reasoning": safe_urgency_reasoning,
            "recommended_action": safe_recommended,
            "limitations_note": vision_note,
            "human_verification_required": True,
            "error_code": vision_error_code,
            "error_detail": vision_error_detail,
            "raw_structured_json": {
                "provider": "groq_text",
                "vision_available": False,
                "vision_status": "unavailable" if has_media else "not_applicable",
                "visual_inspection_status": "Not performed",
                "visually_verified": False,
                "vision_error_code": vision_error_code,
                "vision_error_detail": vision_error_detail,
                "user_reported_context": description.strip(),
                "observed_evidence": [],
                "ai_inferences": inferences_clean,
                "confidence_is_validated": True,
                "human_verification_required": True,
                "parsed": data,
            },
        }
    except Exception as exc:
        err_code, err = _classify_groq_error(exc)
        _record_groq_error(err, error_code=err_code)
        logger.warning("Groq text classification failed (%s): %s", err_code, err)
        return None


def summarize_with_groq(prompt: str) -> Optional[Dict[str, Any]]:
    """Generate strict JSON operational summary from real DB records using Groq text model."""
    settings = get_settings()
    client = _get_groq_client()
    if client is None:
        return None
    try:
        resp = client.chat.completions.create(
            model=settings.GROQ_MODEL,
            messages=[
                {
                    "role": "system",
                    "content": (
                        "You are PAANI ALERT's incident operations analyst. "
                        "Return ONLY valid JSON with keys: summary_text (string, 3-4 factual sentences) "
                        "and key_recommendations (list of 3 short strings). Use ONLY provided database records."
                    ),
                },
                {"role": "user", "content": prompt},
            ],
            response_format={"type": "json_object"},
            temperature=0.2,
            max_tokens=1200,
        )
        data = _parse_json_object(resp.choices[0].message.content or "")
        summary_text = str(data.get("summary_text") or "").strip()
        recs = [str(r).strip() for r in (data.get("key_recommendations") or []) if str(r).strip()][:5]
        if not summary_text:
            return None
        _record_groq_success(settings.GROQ_MODEL)
        return {
            "ai_source": "groq_text",
            "provider_label": "Groq Text Fallback",
            "model_name": settings.GROQ_MODEL,
            "summary_text": summary_text,
            "key_recommendations": recs,
        }
    except Exception as exc:
        err_code, err = _classify_groq_error(exc)
        _record_groq_error(err, error_code=err_code)
        logger.warning("Groq summary failed (%s): %s", err_code, err)
        return None


def compare_duplicate_with_groq(prompt: str) -> Optional[Dict[str, Any]]:
    """Text-only duplicate complaint comparison via Groq."""
    settings = get_settings()
    client = _get_groq_client()
    if client is None:
        return None
    try:
        resp = client.chat.completions.create(
            model=settings.GROQ_MODEL,
            messages=[
                {
                    "role": "system",
                    "content": (
                        "Return ONLY valid JSON with keys: likely_duplicate (bool), "
                        "confidence (float 0.0-1.0), explanation (concise string)."
                    ),
                },
                {"role": "user", "content": prompt},
            ],
            response_format={"type": "json_object"},
            temperature=0.1,
            max_tokens=512,
        )
        data = _parse_json_object(resp.choices[0].message.content or "")
        _record_groq_success(settings.GROQ_MODEL)
        return {
            "likely_duplicate": bool(data.get("likely_duplicate", False)),
            "confidence": max(0.0, min(1.0, float(data.get("confidence", 0.5)))),
            "explanation": str(data.get("explanation") or "")[:240],
        }
    except Exception as exc:
        err_code, err = _classify_groq_error(exc)
        _record_groq_error(err, error_code=err_code)
        logger.warning("Groq duplicate compare failed (%s): %s", err_code, err)
        return None


def chat_with_groq(system_prompt: str, user_message: str) -> Optional[Dict[str, str]]:
    """Multilingual English/Urdu/Roman Urdu text chat response via Groq."""
    settings = get_settings()
    client = _get_groq_client()
    if client is None:
        return None
    try:
        resp = client.chat.completions.create(
            model=settings.GROQ_MODEL,
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_message},
            ],
            temperature=0.3,
            max_tokens=1200,
        )
        reply = (resp.choices[0].message.content or "").strip()
        if not reply:
            return None
        _record_groq_success(settings.GROQ_MODEL)
        return {
            "reply": reply,
            "ai_source": "groq_text",
            "provider_label": "Groq Text Fallback",
            "model_name": settings.GROQ_MODEL,
        }
    except Exception as exc:
        err_code, err = _classify_groq_error(exc)
        _record_groq_error(err, error_code=err_code)
        logger.warning("Groq assistant chat failed (%s): %s", err_code, err)
        return None
