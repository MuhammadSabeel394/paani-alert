import json
import sys
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import pytest

BACKEND_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND_DIR))

from app.core.config import get_settings  # noqa: E402
from app.services import gemini_service, groq_service  # noqa: E402


@pytest.fixture(autouse=True)
def _reset_caches_and_env(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "test-gemini-key-placeholder-1234567890")
    monkeypatch.setenv("GEMINI_MODEL", "gemini-3.5-flash")
    monkeypatch.setenv("GEMINI_FALLBACK_MODEL", "gemini-3.5-flash-lite")
    monkeypatch.setenv("GEMINI_MAX_503_RETRIES", "2")
    monkeypatch.setenv("GROQ_API_KEY", "gsk_test_groq_key_placeholder_1234567890")
    monkeypatch.setenv("GROQ_MODEL", "openai/gpt-oss-120b")
    get_settings.cache_clear()
    gemini_service._GEMINI_HEALTH_CACHE.update(
        {"checked_at": 0.0, "live": False, "status": "unconfigured", "model": None, "error": None, "error_code": None}
    )
    groq_service._GROQ_HEALTH_CACHE.update(
        {"checked_at": 0.0, "live": False, "status": "unconfigured", "model": None, "error": None, "error_code": None}
    )
    yield
    get_settings.cache_clear()


def _fake_groq_response(payload: dict):
    msg = SimpleNamespace(content=json.dumps(payload))
    choice = SimpleNamespace(message=msg)
    return SimpleNamespace(choices=[choice])


def test_gemini_429_no_retry_and_groq_text_fallback():
    fake_gemini = MagicMock()
    fake_gemini.models.generate_content.side_effect = RuntimeError("429 RESOURCE_EXHAUSTED: Quota exceeded")

    fake_groq = MagicMock()
    fake_groq.chat.completions.create.return_value = _fake_groq_response(
        {
            "detected_category": "broken_pipeline",  # must be downgraded by safety guardrail!
            "subcategory": "pipe_issue",
            "severity_category": "high",
            "urgency_score": 72,
            "confidence_estimate": 0.58,
            "ai_inferences": ["Report mentions a leaking roadside pipe."],
            "safety_concerns": ["Wet road slip risk"],
            "explanation": "Text report describes a possible leak; visual verification is needed.",
            "urgency_reasoning": "Based on written citizen description only.",
            "recommended_action": "Dispatch inspector to verify on-site.",
        }
    )

    with patch.object(gemini_service, "_get_genai_client", return_value=fake_gemini), \
         patch.object(groq_service, "_get_groq_client", return_value=fake_groq), \
         patch.object(gemini_service.time, "sleep") as sleep_mock:
        res = gemini_service.analyze_incident_with_gemini(
            image_bytes=b"\xff\xd8\xff\xe0fakejpeg",
            image_mime_type="image/jpeg",
            description="Jamshed Road par pani ki pipe burst ho gayi hai.",
            area="Karachi East",
        )

    # CRITICAL: 429 MUST fail fast with 1 call and zero sleep/retries!
    assert fake_gemini.models.generate_content.call_count == 1
    assert sleep_mock.call_count == 0
    assert gemini_service._GEMINI_HEALTH_CACHE["status"] == "quota_exceeded"

    # CRITICAL: Groq text fallback MUST NEVER receive image bytes or claim pixel inspection
    assert res["ai_source"] == "groq_text"
    assert res["provider_label"] == "Groq Text Fallback"
    assert res["vision_available"] is False
    assert res["vision_status"] == "unavailable"
    assert res["observed_evidence"] == []
    assert res["user_reported_context"] == "Jamshed Road par pani ki pipe burst ho gayi hai."
    assert len(res["ai_inferences"]) >= 1
    assert res["detected_category"] == "water_leakage"  # broken_pipeline blocked from text-only!
    assert res["subcategory"] == "suspected_pipe_leak_unverified"
    assert res["human_verification_required"] is True
    assert res["error_code"] == "quota_exceeded"
    groq_call_messages = fake_groq.chat.completions.create.call_args.kwargs["messages"]
    assert all(isinstance(m["content"], str) for m in groq_call_messages)


def test_gemini_503_exponential_backoff_max_2_retries_then_groq():
    fake_gemini = MagicMock()
    fake_gemini.models.generate_content.side_effect = RuntimeError("503 UNAVAILABLE: high demand")

    fake_groq = MagicMock()
    fake_groq.chat.completions.create.return_value = _fake_groq_response(
        {
            "detected_category": "flooded_street",
            "subcategory": "street_flooding",
            "severity_category": "high",
            "urgency_score": 70,
            "confidence_estimate": 0.55,
            "ai_inferences": ["Reported flooding requires inspection."],
            "safety_concerns": ["Traffic hazard"],
            "explanation": "Text-only fallback triage.",
            "urgency_reasoning": "No image inspected.",
            "recommended_action": "Verify on-site.",
        }
    )

    with patch.object(gemini_service, "_get_genai_client", return_value=fake_gemini), \
         patch.object(groq_service, "_get_groq_client", return_value=fake_groq), \
         patch.object(gemini_service.time, "sleep") as sleep_mock:
        res = gemini_service.analyze_incident_with_gemini(
            image_bytes=b"\xff\xd8\xff\xe0fakejpeg",
            image_mime_type="image/jpeg",
            description="Street flooded after rain",
            area="Karachi Central",
        )

    # 2 models * (1 initial + 2 exponential retries) = 6 calls, sleep delays [1, 2, 1, 2]
    assert fake_gemini.models.generate_content.call_count == 6
    assert [c.args[0] for c in sleep_mock.call_args_list] == [1, 2, 1, 2]
    assert gemini_service._GEMINI_HEALTH_CACHE["status"] == "temporarily_unavailable"
    assert res["ai_source"] == "groq_text"
    assert res["error_code"] == "temporarily_unavailable"
    assert res["vision_status"] == "unavailable"


def test_successful_gemini_image_analysis():
    payload = {
        "water_problem_detected": True,
        "detected_category": "broken_pipeline",
        "subcategory": "roadside_pipe_burst",
        "severity_category": "high",
        "urgency_score": 84,
        "confidence_estimate": 0.91,
        "visible_observations": ["Water spraying out from roadside pipe opening"],
        "safety_concerns": ["Road erosion risk"],
        "explanation": "A roadside pipe appears broken and spraying water onto the street.",
        "urgency_reasoning": "Visible pressurized stream indicates active water loss.",
        "recommended_action": "Verify and isolate feeder valve.",
        "limitations_note": "Exact pipe diameter cannot be determined from this image.",
    }
    fake_gemini = MagicMock()
    fake_gemini.models.generate_content.return_value = SimpleNamespace(text=json.dumps(payload))

    with patch.object(gemini_service, "_get_genai_client", return_value=fake_gemini):
        res = gemini_service.analyze_incident_with_gemini(
            image_bytes=b"\xff\xd8\xff\xe0realphoto",
            image_mime_type="image/jpeg",
            description="Pipe burst near Gurumandir",
            area="Karachi East",
        )

    assert res["ai_source"] == "gemini"
    assert res["provider_label"] == "Gemini Vision"
    assert res["vision_available"] is True
    assert res["vision_status"] == "succeeded"
    assert res["detected_category"] == "broken_pipeline"
    assert res["observed_evidence"] == ["Water spraying out from roadside pipe opening"]
    assert res["user_reported_context"] == "Pipe burst near Gurumandir"
    assert len(res["ai_inferences"]) == 1
    assert res["confidence_is_validated"] is True
    assert res["confidence_estimate"] == 0.91
    assert res["human_verification_required"] is True
    assert gemini_service._GEMINI_HEALTH_CACHE["status"] == "online"


def test_groq_unavailable_and_complete_provider_failure():
    fake_gemini = MagicMock()
    fake_gemini.models.generate_content.side_effect = RuntimeError("504 DEADLINE_EXCEEDED: timed out")

    fake_groq = MagicMock()
    fake_groq.chat.completions.create.side_effect = RuntimeError("503 service unavailable")
    fake_groq.models.list.side_effect = RuntimeError("503 service unavailable")

    with patch.object(gemini_service, "_get_genai_client", return_value=fake_gemini), \
         patch.object(groq_service, "_get_groq_client", return_value=fake_groq):
        res = gemini_service.analyze_incident_with_gemini(
            image_bytes=b"\xff\xd8\xff\xe0realphoto",
            image_mime_type="image/jpeg",
            description="Pani ki pipe tooti hai near Tariq Road",
            area="Karachi East",
        )

        health = gemini_service.get_gemini_health(force_probe=True)

    assert res["ai_source"] == "fallback_heuristic"
    assert res["provider_label"] == "Heuristic Fallback"
    assert res["analysis_status"] == "failed"
    assert res["vision_available"] is False
    assert res["vision_status"] == "unavailable"
    assert res["observed_evidence"] == []
    assert res["detected_category"] == "water_leakage"  # never confirm broken_pipeline without vision!
    assert res["confidence_estimate"] is None
    assert res["confidence_is_validated"] is False
    assert res["human_verification_required"] is True
    assert res["error_code"] == "timeout"

    assert health["gemini_label"] == "Timeout"
    assert health["groq_label"] == "Temporarily Unavailable"
    assert health["groq_vision_capable"] is False
    assert health["active_analysis_mode"] == "Heuristic Fallback"


def test_groq_health_distinguishes_errors_and_avoids_completions():
    # 1. Valid model present in models.list() -> Online without calling chat.completions.create
    c_ok = MagicMock()
    c_ok.models.list.return_value = SimpleNamespace(data=[SimpleNamespace(id="openai/gpt-oss-120b")])
    with patch.object(groq_service, "_get_groq_client", return_value=c_ok):
        h_ok = groq_service.get_groq_health(force_probe=True)
    assert h_ok["groq_live"] is True
    assert h_ok["groq_label"] == "Online"
    assert c_ok.chat.completions.create.call_count == 0

    # 2. Missing model -> Invalid Model
    c_missing = MagicMock()
    c_missing.models.list.return_value = SimpleNamespace(data=[SimpleNamespace(id="some-other-model")])
    with patch.object(groq_service, "_get_groq_client", return_value=c_missing):
        h_missing = groq_service.get_groq_health(force_probe=True)
    assert h_missing["groq_status"] == "invalid_model"
    assert h_missing["groq_label"] == "Invalid Model"

    # 3. Invalid API key (401) -> Invalid API Key
    c_auth = MagicMock()
    c_auth.models.list.side_effect = RuntimeError("401 invalid_api_key")
    with patch.object(groq_service, "_get_groq_client", return_value=c_auth):
        h_auth = groq_service.get_groq_health(force_probe=True)
    assert h_auth["groq_status"] == "invalid_api_key"
    assert h_auth["groq_label"] == "Invalid API Key"

    # 4. Rate limit (429) -> Quota Exceeded
    c_quota = MagicMock()
    c_quota.models.list.side_effect = RuntimeError("429 rate_limit_exceeded")
    with patch.object(groq_service, "_get_groq_client", return_value=c_quota):
        h_quota = groq_service.get_groq_health(force_probe=True)
    assert h_quota["groq_status"] == "quota_exceeded"
    assert h_quota["groq_label"] == "Quota Exceeded"


def test_groq_health_online_and_assistant_fallback():
    fake_gemini = MagicMock()
    fake_gemini.models.generate_content.side_effect = RuntimeError("429 quota exceeded")

    fake_groq = MagicMock()
    fake_groq.chat.completions.create.return_value = SimpleNamespace(
        choices=[SimpleNamespace(message=SimpleNamespace(content="Assalam-o-Alaikum! Apni report form par submit karein."))]
    )

    from app.db.database import SessionLocal

    db = SessionLocal()
    try:
        with patch.object(gemini_service, "_get_genai_client", return_value=fake_gemini), \
             patch.object(groq_service, "_get_groq_client", return_value=fake_groq):
            chat = gemini_service.chat_with_assistant(
                db, message="Yahan pani ki pipe leak ho rahi hai.", history=[]
            )
            health = gemini_service.get_gemini_health(force_probe=False)
    finally:
        db.close()

    assert chat["ai_source"] == "groq_text"
    assert chat["provider_label"] == "Groq Text Fallback"
    assert chat["detected_language"] == "roman_ur"
    assert health["gemini_label"] == "Quota Exceeded"
    assert health["groq_label"] == "Online"
    assert health["active_analysis_mode"] == "Groq Text Fallback"


def test_groq_text_fallback_presentation_and_hazard_guardrails():
    """
    When Gemini Vision is unavailable and Groq processes only a broken-pipeline text report:
    - Never outputs visual-inspection phrases ('the image shows', 'appears visually', 'observed in the image')
    - Sets visual_inspection_status='Not performed' and visually_verified=False
    - Drops invented hazards (electrical, structural, water depth, traffic) not in citizen text
    - Downgrades broken_pipeline -> water_leakage / suspected_pipe_leak_unverified
    - Separates citizen-reported context from AI inferences and keeps text-model confidence distinct
    """
    fake_groq = MagicMock()
    fake_groq.chat.completions.create.return_value = SimpleNamespace(
        choices=[
            SimpleNamespace(
                message=SimpleNamespace(
                    content=(
                        '{"detected_category":"broken_pipeline","subcategory":"pipe_burst",'
                        '"severity_category":"critical","urgency_score":82,"confidence_estimate":0.72,'
                        '"ai_inferences":["The image shows a ruptured main pipeline with knee-deep water.",'
                        '"Text indicates a reported pipeline leak requiring field inspection."],'
                        '"safety_concerns":["Possible electrical wire contact hazard",'
                        '"Structural damage to nearby building foundation",'
                        '"Severe traffic disruption expected",'
                        '"Water is estimated to be 2 feet deep"],'
                        '"explanation":"The image shows a broken pipeline and it appears visually severe as observed in the image.",'
                        '"urgency_reasoning":"Appears visually urgent based on citizen text.",'
                        '"recommended_action":"Dispatch inspector to inspect the reported site and verify conditions."}'
                    )
                )
            )
        ]
    )

    with patch.object(gemini_service, "_get_genai_client", return_value=None), \
         patch.object(groq_service, "_get_groq_client", return_value=fake_groq):
        res = gemini_service.analyze_incident_with_gemini(
            images=[(b"\xff\xd8\xff\xe0fake-jpeg", "image/jpeg")],
            description="A broken pipeline is leaking water on Jamshed Road near Bonni Masjid.",
            selected_category="broken_pipeline",
            area="Karachi East",
            place_name="Bonni Masjid, Jamshed Road",
        )

    assert res["ai_source"] == "groq_text"
    assert res["detected_category"] == "water_leakage"
    assert res["subcategory"] == "suspected_pipe_leak_unverified"
    assert res["severity_category"] != "critical"
    assert res["vision_available"] is False
    assert res["visually_verified"] is False
    assert res["visual_inspection_status"] == "Not performed"
    assert res["human_verification_required"] is True
    assert res["observed_evidence"] == []
    assert "Text-model confidence, not visual confidence" in res["confidence_note"]
    assert res["user_reported_context"] == "A broken pipeline is leaking water on Jamshed Road near Bonni Masjid."

    # Forbidden visual phrases scrubbed from every text field
    combined = " ".join(
        [res["explanation"], res["urgency_reasoning"], res["recommended_action"]] + res["ai_inferences"]
    ).lower()
    for banned in ("the image shows", "appears visually", "observed in the image"):
        assert banned not in combined

    # Unsupported invented hazards removed
    safety_text = " ".join(res["safety_concerns"]).lower()
    for invented in ("electrical", "structural", "traffic", "2 feet deep"):
        assert invented not in safety_text
    assert "on-site inspection" in safety_text
