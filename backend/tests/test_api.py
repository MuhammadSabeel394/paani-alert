import io
import os
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from PIL import Image

BACKEND_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND_DIR))

# Use isolated temporary test database
TEST_DB = BACKEND_DIR / "test_paani_alert.db"
os.environ["DATABASE_URL"] = f"sqlite:///{TEST_DB.as_posix()}"
os.environ["RATE_LIMIT_ENABLED"] = "false"
os.environ["SEED_DEMO_DATA"] = "true"
os.environ["GEMINI_API_KEY"] = ""
os.environ["GROQ_API_KEY"] = ""
os.environ["DEMO_ADMIN_EMAIL"] = "admin@paanialert.pk"
os.environ["DEMO_ADMIN_PASSWORD"] = "AdminPaani2026!"
os.environ["DEMO_CITIZEN_EMAIL"] = "citizen@paanialert.pk"
os.environ["DEMO_CITIZEN_PASSWORD"] = "CitizenPaani2026!"

from app.core.config import get_settings  # noqa: E402

get_settings.cache_clear()

from app.db.database import Base, SessionLocal, engine  # noqa: E402
from app.main import app  # noqa: E402


@pytest.fixture(scope="module")
def client():
    if TEST_DB.exists():
        TEST_DB.unlink()
    Base.metadata.drop_all(bind=engine)
    with TestClient(app) as c:
        yield c
    engine.dispose()
    if TEST_DB.exists():
        TEST_DB.unlink()


def _make_sample_png() -> bytes:
    img = Image.new("RGB", (320, 240), (50, 130, 210))
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def test_health_and_seeded_incidents(client: TestClient):
    r = client.get("/api/health")
    assert r.status_code == 200
    body = r.json()
    assert body["status"] == "ok"
    assert body["gemini_configured"] is False

    inc = client.get("/api/incidents")
    assert inc.status_code == 200
    data = inc.json()
    assert data["total"] >= 16
    assert data["demo_data_present"] is True


def test_analyze_preview_and_submit_incident(client: TestClient):
    png = _make_sample_png()
    preview = client.post(
        "/api/incidents/analyze-preview",
        data={
            "description": "Gulshan mein pani ki pipe burst ho gayi hai, main road flooded near school",
            "category": "broken_pipeline",
            "area": "Gulshan-e-Iqbal",
        },
        files={"photo": ("leak.png", png, "image/png")},
    )
    assert preview.status_code == 200
    p = preview.json()
    assert p["ai_source"] == "fallback_heuristic"
    assert p["provider_label"] == "Heuristic Fallback"
    # SAFETY: Heuristic text-only fallback must NOT confirm `broken_pipeline` without vision inspection!
    assert p["detected_category"] == "water_leakage"
    assert p["subcategory"] == "suspected_pipe_leak_unverified"
    assert p["vision_available"] is False
    assert p["vision_status"] == "unavailable"
    assert p["observed_evidence"] == []
    assert p["confidence_estimate"] is None
    assert p["confidence_is_validated"] is False
    assert p["human_verification_required"] is True
    assert p["urgency_score"] >= 70

    # Submit report near existing Hyderi Market incident to verify duplicate warning
    created = client.post(
        "/api/incidents",
        data={
            "title": "Burst pipeline outside Hyderi Market gate",
            "description": "Water gushing out of broken roadside pipe flooding Hyderi Market lane.",
            "category": "broken_pipeline",
            "latitude": "24.9386",
            "longitude": "67.0403",
            "area": "North Nazimabad",
            "address_hint": "Hyderi Market Main Gate",
            "location_source": "gps",
            "affected_people_estimate": "120",
        },
        files={"photo": ("hyderi.png", png, "image/png")},
    )
    assert created.status_code == 201
    item = created.json()
    assert item["complaint_id"].startswith("PA-")
    assert item["photo_url"].startswith("/uploads/")
    assert item["possible_duplicate_of"] is not None
    assert item["ai_analysis"] is not None
    assert item["priority_score"] > 50

    # Track endpoint works
    tracked = client.get(f"/api/incidents/track/{item['complaint_id']}")
    assert tracked.status_code == 200
    assert tracked.json()["complaint_id"] == item["complaint_id"]


def test_reject_outside_karachi_and_bad_upload(client: TestClient):
    r = client.post(
        "/api/incidents",
        data={
            "title": "Wrong city test",
            "description": "Testing coordinate bounds check outside Karachi",
            "category": "water_leakage",
            "latitude": "33.6844",
            "longitude": "73.0479",
        },
    )
    assert r.status_code == 400

    bad = client.post(
        "/api/incidents/analyze-preview",
        data={"description": "Invalid upload"},
        files={"photo": ("evil.txt", b"not an image", "text/plain")},
    )
    assert bad.status_code == 400


def test_tanker_request_and_queue_calculation(client: TestClient):
    q_before = client.get("/api/tankers/queue").json()
    active_before = q_before["total_active_in_queue"]

    req = client.post(
        "/api/tankers",
        json={
            "requester_name": "Tariq Mahmood",
            "phone": "0300-1234567",
            "area": "PECHS",
            "location_details": "Block 2, Street 5, House 12",
            "quantity_gallons": 2000,
            "household_count": 5,
        },
    )
    assert req.status_code == 201
    body = req.json()
    assert body["request_id"].startswith("TK-")
    assert body["phone"] is None  # Privacy masked on public response
    assert body["phone_masked"].startswith("030")
    assert body["queue_position"] == active_before + 1

    tracked = client.get(f"/api/tankers/track/{body['request_id']}")
    assert tracked.status_code == 200
    assert tracked.json()["queue_position"] == body["queue_position"]


def test_multilingual_assistant_grounded_tools(client: TestClient):
    # Roman Urdu complaint tracking
    r1 = client.post(
        "/api/assistant/chat",
        json={"message": "PA-2026-1001 ka status kya hai?"},
    )
    assert r1.status_code == 200
    d1 = r1.json()
    assert d1["detected_language"] == "roman_ur"
    assert "PA-2026-1001" in d1["reply"]
    assert any(t["tool_name"] == "lookup_complaint_by_id" for t in d1["tools_used"])

    # Area search in Roman Urdu
    r2 = client.post(
        "/api/assistant/chat",
        json={"message": "North Nazimabad mein pani jama hai."},
    )
    assert r2.status_code == 200
    d2 = r2.json()
    assert d2["detected_language"] == "roman_ur"
    assert d2["suggested_draft_report"] is not None

    # Non-existent complaint must not be invented
    r3 = client.post(
        "/api/assistant/chat",
        json={"message": "Check status of PA-2099-9999"},
    )
    assert r3.status_code == 200
    reply_low = r3.json()["reply"].lower()
    assert "no complaint" in reply_low or "not found" in reply_low or "nahi mili" in reply_low


def test_admin_rbac_and_status_updates(client: TestClient):
    # Unauthenticated admin call rejected
    assert client.get("/api/admin/overview").status_code == 401

    # Citizen role rejected
    cit_login = client.post(
        "/api/auth/login",
        json={"email": "citizen@paanialert.pk", "password": "CitizenPaani2026!"},
    )
    assert cit_login.status_code == 200
    cit_token = cit_login.json()["access_token"]
    assert (
        client.get("/api/admin/overview", headers={"Authorization": f"Bearer {cit_token}"}).status_code
        == 403
    )

    # Admin login succeeds
    adm_login = client.post(
        "/api/auth/login",
        json={"email": "admin@paanialert.pk", "password": "AdminPaani2026!"},
    )
    assert adm_login.status_code == 200
    adm_headers = {"Authorization": f"Bearer {adm_login.json()['access_token']}"}

    ov = client.get("/api/admin/overview", headers=adm_headers)
    assert ov.status_code == 200
    assert ov.json()["counts"]["total_incidents"] >= 16

    # Update incident status & verification
    upd = client.patch(
        "/api/admin/incidents/PA-2026-1003",
        headers=adm_headers,
        json={"is_verified": True, "status": "in_progress", "admin_notes": "Merged review with PA-2026-1001"},
    )
    assert upd.status_code == 200
    assert upd.json()["is_verified"] is True
    assert upd.json()["status"] == "in_progress"

    # Update tanker status
    t_upd = client.patch(
        "/api/admin/tankers/TK-2026-2003",
        headers=adm_headers,
        json={"status": "dispatched", "assigned_tanker_code": "KWS-T-21"},
    )
    assert t_upd.status_code == 200
    assert t_upd.json()["status"] == "dispatched"
    assert t_upd.json()["assigned_tanker_code"] == "KWS-T-21"


def test_analytics_and_summary(client: TestClient):
    an = client.get("/api/analytics")
    assert an.status_code == 200
    body = an.json()
    assert body["totals"]["total_reports"] >= 16
    assert len(body["by_area"]) > 4
    assert len(body["by_locality"]) > 5
    assert len(body["daily_trend"]) == 7

    sm = client.get("/api/incidents/summary")
    assert sm.status_code == 200
    assert sm.json()["incident_count_analyzed"] >= 16


def test_broad_area_and_exact_locality_workflow(client: TestClient):
    meta = client.get("/api/incidents/meta/areas")
    assert meta.status_code == 200
    meta_body = meta.json()
    district_names = {d["name"] for d in meta_body["districts"]}
    for required in ("Karachi East", "Karachi Central", "Karachi South", "Karachi West", "Korangi", "Malir"):
        assert required in district_names

    loc_names = {l["name"] for l in meta_body["localities"]}
    for required_loc in (
        "Jamshed Road",
        "Islamia College",
        "Guru Mandir",
        "Soldier Bazaar",
        "Garden East",
        "Burns Road",
        "Bahadurabad",
        "PECHS",
        "Gulshan-e-Iqbal",
        "North Nazimabad",
        "Clifton",
        "DHA",
        "Orangi Town",
        "Scheme 33",
    ):
        assert required_loc in loc_names

    # Reverse geocoding endpoint
    rev = client.get("/api/incidents/reverse-geocode?lat=24.8812&lng=67.0439")
    assert rev.status_code == 200
    rev_body = rev.json()
    assert "area" in rev_body and "locality" in rev_body

    # Create incident with separate broad area + custom Urdu/Roman Urdu locality
    created = client.post(
        "/api/incidents",
        data={
            "title": "Water leak near Bonni Masjid",
            "description": "Jamshed Road mein Bonni Masjid ke qareeb pani leak ho raha hai.",
            "category": "water_leakage",
            "area": "Karachi East",
            "locality": "Bonni Masjid Lane (بونی مسجد)",
            "address_hint": "Opposite Gate 2, Jamshed Road",
            "latitude": "24.8815",
            "longitude": "67.0442",
            "location_source": "map_pin",
            "affected_people_estimate": "60",
        },
    )
    assert created.status_code == 201
    inc = created.json()
    assert inc["area"] == "Karachi East"
    assert inc["locality"] == "Bonni Masjid Lane (بونی مسجد)"
    assert inc["address_hint"] == "Opposite Gate 2, Jamshed Road"

    # Filter public list by broad area & exact locality
    filtered = client.get("/api/incidents", params={"area": "Karachi East", "locality": "Bonni Masjid"})
    assert filtered.status_code == 200
    ids = [i["complaint_id"] for i in filtered.json()["items"]]
    assert inc["complaint_id"] in ids

    # Filter admin overview by broad area, locality, category, severity
    adm_login = client.post(
        "/api/auth/login",
        json={"email": "admin@paanialert.pk", "password": "AdminPaani2026!"},
    )
    headers = {"Authorization": f"Bearer {adm_login.json()['access_token']}"}
    ov = client.get(
        "/api/admin/overview",
        headers=headers,
        params={
            "area": "Karachi East",
            "locality": "Bonni Masjid",
            "category": "water_leakage",
            "severity": inc["urgency_level"],
        },
    )
    assert ov.status_code == 200
    adm_ids = [i["complaint_id"] for i in ov.json()["incidents"]]
    assert inc["complaint_id"] in adm_ids


def _make_sample_mp4(tmp_path: Path) -> bytes:
    """Create a real playable 2-second MP4 clip with OpenCV (blue water pool on asphalt)."""
    import cv2
    import numpy as np

    video_path = tmp_path / "sample_water.mp4"
    fourcc = cv2.VideoWriter_fourcc(*"mp4v")
    writer = cv2.VideoWriter(str(video_path), fourcc, 10.0, (320, 240))
    for frame_idx in range(20):
        frame = np.full((240, 320, 3), (85, 80, 75), dtype=np.uint8)
        # Sky
        frame[:90, :] = (210, 185, 150)
        # Expanding blue water ripple
        radius = 45 + (frame_idx % 8) * 3
        cv2.ellipse(frame, (160, 175), (radius * 2, radius), 0, 0, 360, (195, 120, 40), -1)
        writer.write(frame)
    writer.release()
    data = video_path.read_bytes()
    return data


def test_place_search_and_multi_media_video_upload(client: TestClient, tmp_path: Path):
    # 1. Google Maps-style search endpoint returns structured hierarchy
    s = client.get("/api/incidents/search-places?q=Islamia+College&limit=5")
    assert s.status_code == 200
    sb = s.json()
    assert "results" in sb and len(sb["results"]) >= 1
    first = sb["results"][0]
    assert "place_name" in first and "locality" in first and "area" in first
    assert 24.72 <= first["latitude"] <= 25.18

    # 2. Invalid video format & fake mp4 rejected
    bad_ext = client.post(
        "/api/incidents/analyze-preview",
        data={"description": "Testing bad video format"},
        files={"video": ("clip.avi", b"not a valid video", "video/x-msvideo")},
    )
    assert bad_ext.status_code == 400

    fake_mp4 = client.post(
        "/api/incidents",
        data={
            "title": "Fake video test",
            "description": "Trying to upload random bytes as mp4 video",
            "category": "water_leakage",
            "latitude": "24.8812",
            "longitude": "67.0439",
        },
        files={"video": ("fake.mp4", b"this is not an mp4 file at all", "video/mp4")},
    )
    assert fake_mp4.status_code == 400

    # 3. Video-only analyze-preview extracts frames and reports honest analysis_mode="video_frames"
    mp4_bytes = _make_sample_mp4(tmp_path)
    prev_vid = client.post(
        "/api/incidents/analyze-preview",
        data={
            "description": "Drain overflowing near Islamia College Gurumandir",
            "category": "water_accumulation",
            "area": "Karachi East",
            "locality": "Gurumandir",
            "place_name": "Islamia College",
        },
        files={"video": ("leak_clip.mp4", mp4_bytes, "video/mp4")},
    )
    assert prev_vid.status_code == 200
    pv = prev_vid.json()
    assert pv["analysis_mode"] == "video_frames"
    assert pv["frames_analyzed"] >= 1
    assert pv["video_duration_seconds"] is not None

    # 4. Submit report with MULTIPLE images + MP4 video + 5-tier location
    png = _make_sample_png()
    created = client.post(
        "/api/incidents",
        data={
            "title": "Flooded lane beside Islamia College gate",
            "description": "Standing water spreading outside Islamia College after pipe leak.",
            "category": "flooded_street",
            "area": "Karachi East",
            "locality": "Gurumandir",
            "place_name": "Islamia College",
            "address_hint": "Main Jamshed Road entrance",
            "latitude": "24.8794",
            "longitude": "67.0422",
            "location_source": "search",
            "affected_people_estimate": "140",
        },
        files=[
            ("photos", ("photo1.png", png, "image/png")),
            ("photos", ("photo2.png", png, "image/png")),
            ("video", ("flood_clip.mp4", mp4_bytes, "video/mp4")),
        ],
    )
    assert created.status_code == 201
    inc = created.json()
    assert inc["place_name"] == "Islamia College"
    assert inc["locality"] == "Gurumandir"
    assert inc["area"] == "Karachi East"
    assert inc["location_masked"] is True
    assert inc["ai_analysis"]["analysis_mode"] == "mixed"
    assert inc["ai_analysis"]["frames_analyzed"] >= 1
    assert len(inc["attachments"]) == 3
    types = {a["attachment_type"] for a in inc["attachments"]}
    assert types == {"image", "video"}

    # Confirm tracked report & admin overview include attachments and place_name
    tracked = client.get(f"/api/incidents/track/{inc['complaint_id']}")
    assert tracked.status_code == 200
    assert len(tracked.json()["attachments"]) == 3
    assert tracked.json()["place_name"] == "Islamia College"

    adm_login = client.post(
        "/api/auth/login",
        json={"email": "admin@paanialert.pk", "password": "AdminPaani2026!"},
    )
    headers = {"Authorization": f"Bearer {adm_login.json()['access_token']}"}
    ov = client.get(
        "/api/admin/overview",
        headers=headers,
        params={"area": "Karachi East", "locality": "Islamia College", "status": "new"},
    )
    assert ov.status_code == 200
    assert inc["complaint_id"] in [i["complaint_id"] for i in ov.json()["incidents"]]


def test_category_mismatch_end_to_end_workflow(client):
    """
    Complete AI Evidence & Category Mismatch workflow (isolated test DB):
    - Citizen submits 'water_leakage' report with an image showing a severely flooded road.
    - Gemini Vision detects 'flooded_street' independently (no overclaims about cause/depth/location).
    - Backend flags category_mismatch=True, label='Category Mismatch — Human Verification Required'.
    - Original citizen category & description preserved separately from AI visual category & observations.
    - Admin rejects AI category, then confirms AI category — both audited; original AI preserved; no auto-dispatch.
    """
    from types import SimpleNamespace
    from unittest.mock import MagicMock, patch
    from app.services import gemini_service

    img_bytes = _make_sample_png()
    fake_gemini = MagicMock()
    fake_gemini.models.generate_content.return_value = SimpleNamespace(
        text=(
            '{"water_problem_detected":true,"detected_category":"flooded_street",'
            '"subcategory":"submerged_road","severity_category":"high","urgency_score":82,'
            '"confidence_estimate":0.91,'
            '"safety_concerns":["Standing water may obscure road surface hazards"],'
            '"visible_observations":["Broad sheet of water covers the road surface",'
            '"Water proves the cause is a burst main and exact depth of 14 inches"],'
            '"explanation":"Water covers a wide section of the road. This proves the cause is rainfall and exact location is fixed.",'
            '"urgency_reasoning":"Wide road inundation warrants prompt human inspection.",'
            '"recommended_action":"Have a field inspector verify the site and confirm cause and depth.",'
            '"limitations_note":"Image captures surface view only."}'
        )
    )

    with patch.object(gemini_service, "_get_genai_client", return_value=fake_gemini):
        create_res = client.post(
            "/api/incidents",
            data={
                "title": "Water leak near Saddar",
                "description": "I think a water pipe is leaking near the curb.",
                "category": "water_leakage",
                "area": "Karachi South",
                "locality": "Saddar",
                "latitude": "24.8550",
                "longitude": "67.0250",
            },
            files=[("photos", ("flooded_road.png", img_bytes, "image/png"))],
        )
    assert create_res.status_code == 201, create_res.text
    inc = create_res.json()
    cid = inc["complaint_id"]

    assert inc["category"] == "water_leakage"
    assert inc["citizen_category"] == "water_leakage"
    assert inc["ai_detected_category"] == "flooded_street"
    assert inc["category_mismatch"] is True
    assert inc["category_mismatch_status"] == "mismatch_pending"
    assert inc["category_mismatch_label"] == "Category Mismatch — Human Verification Required"
    assert inc["status"] == "new"
    assert inc["human_verification_status"] == "Pending Review"
    assert inc["is_verified"] is False

    ai = inc["ai_analysis"]
    assert ai["ai_source"] == "gemini"
    assert ai["vision_available"] is True
    assert ai["citizen_category"] == "water_leakage"
    assert ai["detected_category"] == "flooded_street"
    assert ai["urgency_score"] == 82
    assert ai["confidence_estimate"] == 0.91
    combined_vis = " ".join(ai["observed_evidence"] + [ai["explanation"], ai["limitations_note"]]).lower()
    assert "does not does not" not in combined_vis
    assert "cannot does not" not in combined_vis
    assert "exact depth of" not in combined_vis
    assert "cannot prove the cause of flooding" in ai["limitations_note"].lower()
    assert ai["limitations_note"].lower().count("cannot prove the cause of flooding") == 1

    login = client.post(
        "/api/auth/login",
        json={"email": "admin@paanialert.pk", "password": "AdminPaani2026!"},
    )
    assert login.status_code == 200
    headers = {"Authorization": f"Bearer {login.json()['access_token']}"}

    ov = client.get("/api/admin/overview?mismatch_status=mismatch_pending", headers=headers)
    assert ov.status_code == 200
    assert ov.json()["counts"]["category_mismatches"] >= 1
    assert any(i["complaint_id"] == cid for i in ov.json()["incidents"])

    # Reject AI category -> keeps citizen category, audits decision, no auto-dispatch
    rej = client.patch(
        f"/api/admin/incidents/{cid}",
        headers=headers,
        json={"category_decision": "reject_ai", "category_review_note": "Initial report kept pending field check."},
    )
    assert rej.status_code == 200
    rej_data = rej.json()
    assert rej_data["category"] == "water_leakage"
    assert rej_data["citizen_category"] == "water_leakage"
    assert rej_data["category_review_decision"] == "rejected_ai"
    assert rej_data["category_mismatch_status"] == "ai_rejected"
    assert rej_data["ai_analysis"]["detected_category"] == "flooded_street"
    assert rej_data["status"] == "new"

    # Confirm AI category -> active category becomes flooded_street, citizen original & AI preserved
    conf = client.patch(
        f"/api/admin/incidents/{cid}",
        headers=headers,
        json={"category_decision": "confirm_ai", "category_review_note": "Photo clearly shows flooded road."},
    )
    assert conf.status_code == 200
    conf_data = conf.json()
    assert conf_data["category"] == "flooded_street"
    assert conf_data["citizen_category"] == "water_leakage"
    assert conf_data["ai_analysis"]["detected_category"] == "flooded_street"
    assert conf_data["category_review_decision"] == "confirmed_ai"
    assert conf_data["category_mismatch_status"] == "ai_confirmed"
    assert conf_data["status"] == "new"

    # Audit logs record both decisions
    logs_res = client.get("/api/admin/audit-logs", headers=headers)
    assert logs_res.status_code == 200
    actions = [l["action"] for l in logs_res.json() if l["entity_ref"] == cid]
    assert "category_review_reject_ai" in actions
    assert "category_review_confirm_ai" in actions
