import random
from datetime import datetime, timezone
from typing import List, Optional, Tuple

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile, status
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.geo import (
    KARACHI_AREAS,
    KARACHI_DISTRICTS,
    KARACHI_LOCALITIES,
    is_within_karachi,
    mask_public_coords,
    resolve_area_and_locality,
)
from app.core.rate_limit import rate_limit
from app.core.security import get_optional_user
from app.db.database import get_db
from app.db.models import (
    AIAnalysis,
    AuditLog,
    Incident,
    IncidentAttachment,
    IncidentCategory,
    IncidentStatus,
    User,
    UserRole,
)
from app.schemas.incident import (
    AIAnalysisOut,
    DuplicateCandidateOut,
    IncidentAttachmentOut,
    IncidentListResponse,
    IncidentOut,
    IncidentSummaryResponse,
)
from app.services.duplicate_service import find_potential_duplicates
from app.services.gemini_service import (
    CATEGORY_MISMATCH_LABELS,
    analyze_incident_with_gemini,
    compare_duplicate_with_gemini,
    evaluate_category_mismatch,
    generate_admin_summary,
    sanitize_vision_overclaims,
)
from app.services.groq_service import (
    filter_supported_safety_concerns,
    sanitize_text_only_language,
)
from app.services.geocoding_service import reverse_geocode_place, search_karachi_places
from app.services.image_service import sanitize_image_bytes
from app.services.media_service import (
    extract_frames_from_video_bytes,
    validate_and_save_image,
    validate_and_save_video,
)
from app.services.priority_engine import compute_priority_score

router = APIRouter(prefix="/api/incidents", tags=["Incidents"])

VALID_CATEGORIES = {c.value for c in IncidentCategory}


def _generate_complaint_id(db: Session) -> str:
    year = datetime.now(timezone.utc).year
    for _ in range(20):
        num = random.randint(1100, 9999)
        cid = f"PA-{year}-{num}"
        if not db.query(Incident).filter(Incident.complaint_id == cid).first():
            return cid
    return f"PA-{year}-{int(datetime.now(timezone.utc).timestamp()) % 100000}"


def serialize_incident(inc: Incident, *, is_admin: bool = False) -> IncidentOut:
    if inc.hide_exact_location and not is_admin:
        lat, lng = mask_public_coords(inc.latitude, inc.longitude)
        masked = True
    else:
        lat, lng = inc.latitude, inc.longitude
        masked = False

    ai_out = None
    if inc.ai_analysis:
        a = inc.ai_analysis
        raw = a.raw_structured_json if isinstance(a.raw_structured_json, dict) else {}
        if a.ai_source == "gemini":
            provider_label = "Gemini Vision" if raw.get("vision_available", (a.analysis_mode or "image") != "text_only") else "Gemini Text"
            default_validated = True
        elif a.ai_source == "groq_text":
            provider_label = "Groq Text Fallback"
            default_validated = True
        else:
            provider_label = "Heuristic Fallback"
            default_validated = False

        conf_validated = bool(raw.get("confidence_is_validated", default_validated))
        conf_val = None if (a.ai_source == "fallback_heuristic" and not conf_validated) else a.confidence_estimate
        is_text_only = (a.ai_source != "gemini") or (not bool(raw.get("vision_available", a.ai_source == "gemini" and (a.analysis_mode or "image") != "text_only")))
        vision_avail = bool(raw.get("vision_available", a.ai_source == "gemini" and (a.analysis_mode or "image") != "text_only")) and a.ai_source == "gemini"
        vision_st = str(raw.get("vision_status") or ("succeeded" if vision_avail else ("unavailable" if a.analysis_mode != "text_only" else "not_applicable")))

        # Enforce strict text-only honesty even for previously saved DB records
        user_ctx = str(raw.get("user_reported_context") or inc.description)
        if not vision_avail:
            observed = []
            raw_infs = raw.get("ai_inferences", [a.urgency_reasoning] if a.urgency_reasoning else [])
            ai_inf = [sanitize_text_only_language(str(x)) for x in raw_infs if str(x).strip()]
            safety_out = filter_supported_safety_concerns(a.safety_concerns or [], user_ctx)
            explanation_out = sanitize_text_only_language(a.explanation)
            urgency_reasoning_out = sanitize_text_only_language(a.urgency_reasoning)
            recommended_out = sanitize_text_only_language(a.recommended_action)
            limitations_out = a.limitations_note
            if "not performed" not in limitations_out.lower():
                limitations_out = f"Visual inspection: Not performed. {limitations_out}"
            vis_insp_status = "Not performed"
            vis_verified = False
            visible_obs_out = []
        else:
            observed = [sanitize_vision_overclaims(str(x)) for x in raw.get("observed_evidence", a.visible_observations or []) if str(x).strip()]
            ai_inf = [sanitize_vision_overclaims(str(x)) for x in raw.get("ai_inferences", [a.urgency_reasoning] if a.urgency_reasoning else []) if str(x).strip()]
            safety_out = a.safety_concerns or []
            explanation_out = sanitize_vision_overclaims(a.explanation)
            urgency_reasoning_out = sanitize_vision_overclaims(a.urgency_reasoning)
            recommended_out = a.recommended_action
            limitations_out = sanitize_vision_overclaims(a.limitations_note)
            if "cannot prove the cause" not in limitations_out.lower():
                limitations_out = (
                    f"{limitations_out} Visual analysis cannot prove the cause of flooding, exact water depth, or precise location — human verification is required."
                ).strip()
            vis_insp_status = str(
                raw.get("visual_inspection_status")
                or (
                    "Completed on sampled video frames (admin confirmation required)"
                    if (a.analysis_mode or "") in ("video_frames", "mixed")
                    else "Completed on uploaded media (admin confirmation required)"
                )
            )
            vis_verified = True
            visible_obs_out = observed

        orig_cit_cat = getattr(inc, "citizen_category", None) or inc.category
        mm_flag_db = bool(getattr(inc, "category_mismatch", False))
        mm_status_db = getattr(inc, "category_mismatch_status", None) or "not_evaluated"
        if mm_status_db == "not_evaluated" and vision_avail:
            mm_flag_db, mm_status_db, _ = evaluate_category_mismatch(
                orig_cit_cat, a.detected_category, vision_avail, a.ai_source
            )
        mm_label_db = CATEGORY_MISMATCH_LABELS.get(mm_status_db, "Not Visually Evaluated")

        ai_out = AIAnalysisOut(
            ai_source=a.ai_source,
            provider_label=provider_label,
            model_name=a.model_name,
            analysis_mode=getattr(a, "analysis_mode", None) or "image",
            analysis_status=getattr(a, "analysis_status", None) or "succeeded",
            vision_available=vision_avail,
            vision_status=vision_st,
            visual_inspection_status=vis_insp_status,
            visually_verified=vis_verified,
            subcategory=getattr(a, "subcategory", None),
            frames_analyzed=getattr(a, "frames_analyzed", None),
            video_duration_seconds=getattr(a, "video_duration_seconds", None),
            water_problem_detected=a.water_problem_detected,
            citizen_category=orig_cit_cat,
            detected_category=a.detected_category,
            category_mismatch=mm_flag_db,
            category_mismatch_status=mm_status_db,
            category_mismatch_label=mm_label_db,
            severity_category=a.severity_category,
            urgency_score=a.urgency_score,
            confidence_estimate=conf_val,
            confidence_is_validated=conf_validated,
            confidence_note=(
                "No validated AI confidence — heuristic estimate only."
                if not conf_validated
                else (
                    "Text-model confidence, not visual confidence (no media pixels were inspected)."
                    if is_text_only
                    else "Model-estimated visual confidence."
                )
            ),
            observed_evidence=observed,
            user_reported_context=user_ctx,
            ai_inferences=ai_inf,
            safety_concerns=safety_out,
            visible_observations=visible_obs_out,
            explanation=explanation_out,
            urgency_reasoning=urgency_reasoning_out,
            recommended_action=recommended_out,
            limitations_note=limitations_out,
            human_verification_required=bool(raw.get("human_verification_required", True)),
            error_code=raw.get("vision_error_code"),
            error_detail=raw.get("vision_error_detail") or raw.get("error"),
        )

    attachments_out: List[IncidentAttachmentOut] = []
    for att in getattr(inc, "attachments", None) or []:
        attachments_out.append(
            IncidentAttachmentOut(
                id=att.id,
                attachment_type=att.attachment_type,
                url=f"/uploads/{att.file_path}",
                thumbnail_url=f"/uploads/{att.thumbnail_filename}" if att.thumbnail_filename else None,
                original_filename=att.original_filename,
                file_size_bytes=att.file_size_bytes,
                mime_type=att.mime_type,
                duration_seconds=att.duration_seconds,
                ai_metadata=att.ai_metadata,
                created_at=att.created_at,
            )
        )

    # Derive primary photo_url (first image, else video poster thumbnail, else legacy photo_filename)
    photo_url: Optional[str] = f"/uploads/{inc.photo_filename}" if inc.photo_filename else None
    if not photo_url and attachments_out:
        first_img = next((x for x in attachments_out if x.attachment_type == "image"), None)
        if first_img:
            photo_url = first_img.url
        else:
            first_vid = next((x for x in attachments_out if x.thumbnail_url), None)
            if first_vid:
                photo_url = first_vid.thumbnail_url

    orig_cit_cat_top = getattr(inc, "citizen_category", None) or inc.category
    mm_status_top = getattr(inc, "category_mismatch_status", None) or (
        ai_out.category_mismatch_status if ai_out else "not_evaluated"
    )
    mm_flag_top = bool(getattr(inc, "category_mismatch", False)) or (
        bool(ai_out.category_mismatch) if ai_out else False
    )
    if mm_status_top == "not_evaluated" and ai_out:
        mm_status_top = ai_out.category_mismatch_status
    mm_label_top = CATEGORY_MISMATCH_LABELS.get(mm_status_top, "Not Visually Evaluated")

    return IncidentOut(
        id=inc.id,
        complaint_id=inc.complaint_id,
        title=inc.title,
        description=inc.description,
        category=inc.category,
        citizen_category=orig_cit_cat_top,
        ai_detected_category=ai_out.detected_category if ai_out else None,
        category_mismatch=mm_flag_top,
        category_mismatch_status=mm_status_top,
        category_mismatch_label=mm_label_top,
        category_review_decision=getattr(inc, "category_review_decision", None),
        category_reviewed_by=getattr(inc, "category_reviewed_by", None) if is_admin else None,
        category_reviewed_at=getattr(inc, "category_reviewed_at", None),
        category_review_note=getattr(inc, "category_review_note", None),
        status=inc.status,
        area=inc.area,
        locality=inc.locality or inc.area,
        place_name=getattr(inc, "place_name", None) or None,
        address_hint=inc.address_hint,
        latitude=lat,
        longitude=lng,
        location_masked=masked,
        location_source=inc.location_source,
        photo_url=photo_url,
        attachments=attachments_out,
        reporter_name=inc.reporter_name if is_admin else ("Verified Citizen" if inc.reporter_id else "Anonymous Citizen"),
        affected_people_estimate=inc.affected_people_estimate,
        urgency_level=inc.urgency_level,
        urgency_score=inc.urgency_score,
        priority_score=inc.priority_score,
        priority_breakdown=inc.priority_breakdown,
        possible_duplicate_of=inc.possible_duplicate_of,
        duplicate_confidence=inc.duplicate_confidence,
        duplicate_warning=inc.duplicate_warning,
        related_reports_count=inc.related_reports_count,
        is_verified=inc.is_verified,
        human_verification_status="Verified" if inc.is_verified else "Pending Review",
        verified_at=inc.verified_at,
        verified_by=inc.verified_by if is_admin else None,
        admin_notes=inc.admin_notes,
        is_demo_data=inc.is_demo_data,
        created_at=inc.created_at,
        updated_at=inc.updated_at,
        resolved_at=inc.resolved_at,
        ai_analysis=ai_out,
    )


@router.get("/meta/areas")
def list_karachi_areas():
    settings = get_settings()
    return {
        "districts": KARACHI_DISTRICTS,
        "localities": KARACHI_LOCALITIES,
        "areas": KARACHI_AREAS,
        "media_limits": {
            "max_images": settings.MAX_IMAGES_PER_REPORT,
            "max_image_mb": settings.MAX_UPLOAD_MB,
            "max_videos": settings.MAX_VIDEOS_PER_REPORT,
            "max_video_mb": settings.MAX_VIDEO_MB,
            "max_video_duration_seconds": settings.MAX_VIDEO_DURATION_SECONDS,
            "video_frames_to_analyze": settings.VIDEO_FRAMES_TO_ANALYZE,
        },
        "geocoding_provider": settings.GEOCODING_PROVIDER,
    }


@router.get(
    "/search-places",
    dependencies=[Depends(rate_limit("place_search", 60, 60))],
)
def search_places(
    q: str = Query(..., min_length=2, max_length=160),
    limit: int = Query(default=8, ge=1, le=15),
):
    """Google Maps-style Karachi place search (neighborhoods, roads, colleges, mosques, hospitals, landmarks)."""
    return search_karachi_places(q, limit=limit)


@router.get("/reverse-geocode")
def reverse_geocode(
    lat: float = Query(..., ge=-90, le=90),
    lng: float = Query(..., ge=-180, le=180),
):
    """Reverse geocode a Karachi map pin to suggest place name, parent locality, district, and street."""
    if not is_within_karachi(lat, lng):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Coordinates are outside the Greater Karachi bounding region.",
        )
    return reverse_geocode_place(lat, lng)


@router.post(
    "/analyze-preview",
    response_model=AIAnalysisOut,
    dependencies=[Depends(rate_limit("ai_preview", 20, 60))],
)
async def analyze_preview(
    description: str = Form(default=""),
    category: Optional[str] = Form(default=None),
    area: Optional[str] = Form(default=None),
    locality: Optional[str] = Form(default=None),
    place_name: Optional[str] = Form(default=None),
    photo: Optional[UploadFile] = File(default=None),
    photos: Optional[List[UploadFile]] = File(default=None),
    video: Optional[UploadFile] = File(default=None),
):
    """Run multimodal Gemini image and/or video-frame analysis BEFORE final complaint submission."""
    settings = get_settings()
    images_payload: List[Tuple[bytes, str]] = []

    incoming_photos: List[UploadFile] = []
    if photos:
        incoming_photos.extend([p for p in photos if p and p.filename])
    if photo and photo.filename:
        incoming_photos.append(photo)

    if len(incoming_photos) > settings.MAX_IMAGES_PER_REPORT:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"You can attach up to {settings.MAX_IMAGES_PER_REPORT} images per report.",
        )

    for p in incoming_photos:
        raw = await p.read(settings.max_upload_bytes + 1)
        if len(raw) > settings.max_upload_bytes:
            raise HTTPException(
                status_code=413,
                detail=f"Image '{p.filename}' exceeds {settings.MAX_UPLOAD_MB} MB limit.",
            )
        if raw:
            sanitized_bytes, norm_mime, _, _ = sanitize_image_bytes(raw)
            images_payload.append((sanitized_bytes, norm_mime))

    video_frames: List[bytes] = []
    video_duration: Optional[float] = None
    if video and video.filename:
        raw_v = await video.read(settings.max_video_bytes + 1)
        if not raw_v:
            raise HTTPException(status_code=400, detail="Uploaded video file is empty.")
        if len(raw_v) > settings.max_video_bytes:
            raise HTTPException(
                status_code=413,
                detail=f"Video exceeds {settings.MAX_VIDEO_MB} MB limit.",
            )
        video_duration, video_frames, _ok = extract_frames_from_video_bytes(
            raw_v, video.filename, max_frames=settings.VIDEO_FRAMES_TO_ANALYZE
        )

    if not images_payload and not video_frames and len(description.strip()) < 5:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Please attach a photo, video, or enter a brief description before running AI analysis.",
        )

    location_label = ", ".join(p for p in [(locality or "").strip(), (area or "").strip()] if p) or None
    result = analyze_incident_with_gemini(
        images=images_payload if images_payload else None,
        video_frames=video_frames if video_frames else None,
        video_duration_seconds=video_duration,
        description=description.strip() or "Analyze the uploaded water incident media.",
        selected_category=category,
        area=location_label,
        place_name=(place_name or "").strip() or None,
    )
    return AIAnalysisOut(
        ai_source=result["ai_source"],
        provider_label=result.get("provider_label", "Heuristic Fallback"),
        model_name=result["model_name"],
        analysis_mode=result.get("analysis_mode", "image"),
        analysis_status=result.get("analysis_status", "succeeded"),
        vision_available=bool(result.get("vision_available", False)) and result["ai_source"] == "gemini",
        vision_status=str(result.get("vision_status", "not_applicable")),
        visual_inspection_status=str(
            result.get("visual_inspection_status")
            or ("Completed on uploaded media (admin confirmation required)" if result.get("vision_available") and result["ai_source"] == "gemini" else "Not performed")
        ),
        visually_verified=bool(result.get("visually_verified", False)) and result["ai_source"] == "gemini",
        subcategory=result.get("subcategory"),
        frames_analyzed=result.get("frames_analyzed"),
        video_duration_seconds=result.get("video_duration_seconds"),
        water_problem_detected=result["water_problem_detected"],
        citizen_category=result.get("citizen_category") or category,
        detected_category=result["detected_category"],
        category_mismatch=bool(result.get("category_mismatch", False)),
        category_mismatch_status=str(result.get("category_mismatch_status", "not_evaluated")),
        category_mismatch_label=result.get("category_mismatch_label"),
        severity_category=result["severity_category"],
        urgency_score=result["urgency_score"],
        confidence_estimate=result.get("confidence_estimate"),
        confidence_is_validated=bool(result.get("confidence_is_validated", False)),
        confidence_note=str(result.get("confidence_note", "AI-assisted estimate only.")),
        observed_evidence=result.get("observed_evidence", []),
        user_reported_context=result.get("user_reported_context"),
        ai_inferences=result.get("ai_inferences", []),
        safety_concerns=result["safety_concerns"],
        visible_observations=result["visible_observations"],
        explanation=result["explanation"],
        urgency_reasoning=result["urgency_reasoning"],
        recommended_action=result["recommended_action"],
        limitations_note=result["limitations_note"],
        human_verification_required=bool(result.get("human_verification_required", True)),
        error_code=result.get("error_code"),
        error_detail=result.get("error_detail"),
    )


@router.get("/check-duplicates", response_model=List[DuplicateCandidateOut])
def check_duplicates(
    latitude: float = Query(..., ge=-90, le=90),
    longitude: float = Query(..., ge=-180, le=180),
    title: str = Query(default=""),
    description: str = Query(default=""),
    category: str = Query(default="water_leakage"),
    db: Session = Depends(get_db),
):
    candidates, _ = find_potential_duplicates(
        db,
        latitude=latitude,
        longitude=longitude,
        title=title,
        description=description,
        category=category,
    )
    return [
        DuplicateCandidateOut(
            complaint_id=str(c["complaint_id"]),
            title=str(c["title"]),
            area=str(c["area"]),
            locality=str(getattr(c["incident"], "locality", None) or c["area"]),
            category=str(c["category"]),
            status=str(c["status"]),
            distance_meters=float(c["distance_meters"]),
            text_similarity=float(c["text_similarity"]),
            combined_score=float(c["combined_score"]),
            reason=str(c["reason"]),
        )
        for c in candidates
    ]


@router.get("/summary", response_model=IncidentSummaryResponse)
def get_public_incident_summary(db: Session = Depends(get_db)):
    incidents = db.query(Incident).order_by(Incident.created_at.desc()).all()
    data = generate_admin_summary(db, incidents)
    return IncidentSummaryResponse(**data)


@router.get("", response_model=IncidentListResponse)
def list_incidents(
    category: Optional[str] = Query(default=None),
    status_filter: Optional[str] = Query(default=None, alias="status"),
    urgency: Optional[str] = Query(default=None),
    severity: Optional[str] = Query(default=None),
    area: Optional[str] = Query(default=None),
    locality: Optional[str] = Query(default=None),
    search: Optional[str] = Query(default=None),
    limit: int = Query(default=100, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    current_user: Optional[User] = Depends(get_optional_user),
    db: Session = Depends(get_db),
):
    q = db.query(Incident)
    if category and category != "all":
        q = q.filter(Incident.category == category)
    if status_filter and status_filter != "all":
        q = q.filter(Incident.status == status_filter)
    sev_filter = severity if (severity and severity != "all") else urgency
    if sev_filter and sev_filter != "all":
        q = q.filter(Incident.urgency_level == sev_filter)
    if area and area != "all":
        q = q.filter(Incident.area == area)
    if locality and locality != "all":
        loc_q = f"%{locality.strip()}%"
        q = q.filter(
            (Incident.locality.ilike(loc_q)) | (Incident.place_name.ilike(loc_q))
        )
    if search:
        s = f"%{search.strip()}%"
        q = q.filter(
            (Incident.complaint_id.ilike(s))
            | (Incident.title.ilike(s))
            | (Incident.description.ilike(s))
            | (Incident.area.ilike(s))
            | (Incident.locality.ilike(s))
            | (Incident.place_name.ilike(s))
            | (Incident.address_hint.ilike(s))
        )

    total = q.count()
    items = q.order_by(Incident.created_at.desc()).offset(offset).limit(limit).all()
    is_admin = bool(current_user and current_user.role == UserRole.ADMIN.value)
    demo_present = any(i.is_demo_data for i in items)
    return IncidentListResponse(
        items=[serialize_incident(i, is_admin=is_admin) for i in items],
        total=total,
        demo_data_present=demo_present,
    )


@router.get("/track/{complaint_id}", response_model=IncidentOut)
def track_incident_by_code(
    complaint_id: str,
    current_user: Optional[User] = Depends(get_optional_user),
    db: Session = Depends(get_db),
):
    cid = complaint_id.strip().upper()
    inc = db.query(Incident).filter(Incident.complaint_id == cid).first()
    if not inc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Complaint '{cid}' was not found.",
        )
    is_admin = bool(current_user and current_user.role == UserRole.ADMIN.value)
    return serialize_incident(inc, is_admin=is_admin)


@router.post(
    "",
    response_model=IncidentOut,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(rate_limit("incident_create", 20, 60))],
)
async def create_incident(
    title: str = Form(..., min_length=4, max_length=160),
    description: str = Form(..., min_length=8, max_length=2500),
    category: str = Form(...),
    latitude: float = Form(..., ge=-90, le=90),
    longitude: float = Form(..., ge=-180, le=180),
    area: Optional[str] = Form(default=None),
    locality: Optional[str] = Form(default=None, max_length=160),
    place_name: Optional[str] = Form(default=None, max_length=200),
    address_hint: Optional[str] = Form(default=None),
    location_source: str = Form(default="map_pin"),
    hide_exact_location: bool = Form(default=True),
    reporter_name: Optional[str] = Form(default=None),
    reporter_contact: Optional[str] = Form(default=None),
    affected_people_estimate: int = Form(default=25, ge=1, le=5000),
    photo: Optional[UploadFile] = File(default=None),
    photos: Optional[List[UploadFile]] = File(default=None),
    video: Optional[UploadFile] = File(default=None),
    current_user: Optional[User] = Depends(get_optional_user),
    db: Session = Depends(get_db),
):
    settings = get_settings()
    if category not in VALID_CATEGORIES:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Invalid category. Choose one of: {', '.join(sorted(VALID_CATEGORIES))}",
        )
    if not is_within_karachi(latitude, longitude):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Location pin must be within the Karachi metropolitan area (approx. lat 24.72–25.18, lng 66.65–67.55).",
        )

    incoming_photos: List[UploadFile] = []
    if photos:
        incoming_photos.extend([p for p in photos if p and p.filename])
    if photo and photo.filename:
        incoming_photos.append(photo)

    if len(incoming_photos) > settings.MAX_IMAGES_PER_REPORT:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Maximum {settings.MAX_IMAGES_PER_REPORT} images allowed per report.",
        )

    saved_attachments: List[dict] = []
    images_for_ai: List[Tuple[bytes, str]] = []
    primary_photo_filename: Optional[str] = None
    primary_photo_mime: Optional[str] = None

    for p in incoming_photos:
        meta, sanitized_bytes = await validate_and_save_image(p)
        saved_attachments.append(meta)
        images_for_ai.append((sanitized_bytes, meta["mime_type"]))
        if primary_photo_filename is None:
            primary_photo_filename = meta["file_path"]
            primary_photo_mime = meta["mime_type"]

    video_frames_for_ai: List[bytes] = []
    video_duration: Optional[float] = None
    if video and video.filename:
        v_meta, v_frames = await validate_and_save_video(video)
        saved_attachments.append(v_meta)
        video_frames_for_ai = v_frames
        video_duration = v_meta.get("duration_seconds")
        if primary_photo_filename is None and v_meta.get("thumbnail_filename"):
            primary_photo_filename = v_meta["thumbnail_filename"]
            primary_photo_mime = "image/jpeg"

    clean_place = (place_name or "").strip() or None
    resolved_area, resolved_locality = resolve_area_and_locality(area, locality, latitude, longitude)
    location_label = ", ".join(
        part for part in [clean_place, resolved_locality if resolved_locality != clean_place else None, resolved_area]
        if part
    )

    # 1. Run Gemini multimodal assessment (images and/or representative video frames)
    ai_res = analyze_incident_with_gemini(
        images=images_for_ai if images_for_ai else None,
        video_frames=video_frames_for_ai if video_frames_for_ai else None,
        video_duration_seconds=video_duration,
        description=f"{title.strip()}. {description.strip()}",
        selected_category=category,
        area=location_label,
        place_name=clean_place,
    )

    # Attach summary AI metadata onto attachment rows
    for att_meta in saved_attachments:
        if att_meta["attachment_type"] == "video":
            att_meta["ai_metadata"] = {
                "analysis_mode": ai_res.get("analysis_mode"),
                "frames_analyzed": ai_res.get("frames_analyzed"),
                "ai_source": ai_res.get("ai_source"),
                "model_name": ai_res.get("model_name"),
            }
        else:
            att_meta["ai_metadata"] = {
                "analysis_mode": ai_res.get("analysis_mode"),
                "ai_source": ai_res.get("ai_source"),
                "model_name": ai_res.get("model_name"),
            }

    # 2. Duplicate detection via geo proximity + token cosine + optional Gemini compare
    dup_candidates, related_count = find_potential_duplicates(
        db,
        latitude=latitude,
        longitude=longitude,
        title=title.strip(),
        description=description.strip(),
        category=category,
    )
    possible_dup_of: Optional[str] = None
    dup_conf: Optional[float] = None
    dup_warn: Optional[str] = None
    if dup_candidates:
        top = dup_candidates[0]
        score = float(top["combined_score"])
        gemini_verdict_note = ""
        if score >= 0.42:
            g_cmp = compare_duplicate_with_gemini(
                f"{title}. {description}",
                category,
                str(top["title"]),
                str(top["incident"].description),
                str(top["category"]),
                float(top["distance_meters"]),
            )
            if g_cmp and g_cmp.get("likely_duplicate"):
                score = round(min(1.0, 0.65 * score + 0.35 * float(g_cmp.get("confidence", score))), 3)
                gemini_verdict_note = f" Gemini check: {g_cmp.get('explanation', '')}"
        if score >= 0.50:
            possible_dup_of = str(top["complaint_id"])
            dup_conf = score
            dup_warn = f"Possible duplicate of {possible_dup_of} ({top['reason']}).{gemini_verdict_note}"

    # 3. Transparent Priority Engine
    p_score, p_breakdown = compute_priority_score(
        ai_urgency_score=int(ai_res["urgency_score"]),
        severity_level=str(ai_res["severity_category"]),
        category=category,
        affected_people_estimate=affected_people_estimate,
        related_reports_count=related_count,
    )

    complaint_id = _generate_complaint_id(db)
    now = datetime.now(timezone.utc)

    # Compare original citizen category vs Gemini Vision detected visual category.
    # NEVER auto-change inc.category or auto-dispatch teams!
    mm_flag, mm_status, mm_label = evaluate_category_mismatch(
        category,
        str(ai_res.get("detected_category") or ""),
        bool(ai_res.get("vision_available", False)),
        str(ai_res.get("ai_source") or ""),
    )

    inc = Incident(
        complaint_id=complaint_id,
        title=title.strip(),
        description=description.strip(),
        category=category,
        citizen_category=category,
        category_mismatch=mm_flag,
        category_mismatch_status=mm_status,
        status=IncidentStatus.NEW.value,
        area=resolved_area,
        locality=resolved_locality,
        place_name=clean_place,
        address_hint=address_hint.strip() if address_hint else None,
        latitude=latitude,
        longitude=longitude,
        location_source=location_source if location_source in ("gps", "map_pin", "area_center", "search") else "map_pin",
        hide_exact_location=hide_exact_location,
        photo_filename=primary_photo_filename,
        photo_mime_type=primary_photo_mime,
        reporter_id=current_user.id if current_user else None,
        reporter_name=(reporter_name or (current_user.full_name if current_user else None)),
        reporter_contact=reporter_contact.strip() if reporter_contact else None,
        affected_people_estimate=affected_people_estimate,
        urgency_level=str(ai_res["severity_category"]),
        urgency_score=int(ai_res["urgency_score"]),
        priority_score=p_score,
        priority_breakdown=p_breakdown,
        possible_duplicate_of=possible_dup_of,
        duplicate_confidence=dup_conf,
        duplicate_warning=dup_warn,
        related_reports_count=related_count,
        is_verified=False,
        is_demo_data=False,
        created_at=now,
        updated_at=now,
    )
    db.add(inc)
    db.flush()

    for att_meta in saved_attachments:
        db.add(
            IncidentAttachment(
                incident_id=inc.id,
                attachment_type=att_meta["attachment_type"],
                file_path=att_meta["file_path"],
                original_filename=att_meta["original_filename"],
                file_size_bytes=att_meta["file_size_bytes"],
                mime_type=att_meta["mime_type"],
                duration_seconds=att_meta.get("duration_seconds"),
                thumbnail_filename=att_meta.get("thumbnail_filename"),
                ai_metadata=att_meta.get("ai_metadata"),
                created_at=now,
            )
        )

    analysis = AIAnalysis(
        incident_id=inc.id,
        ai_source=ai_res["ai_source"],
        model_name=ai_res["model_name"],
        analysis_mode=ai_res.get("analysis_mode", "image"),
        analysis_status=ai_res.get("analysis_status", "succeeded"),
        subcategory=ai_res.get("subcategory"),
        frames_analyzed=ai_res.get("frames_analyzed"),
        video_duration_seconds=ai_res.get("video_duration_seconds"),
        water_problem_detected=ai_res["water_problem_detected"],
        detected_category=ai_res["detected_category"],
        severity_category=ai_res["severity_category"],
        urgency_score=ai_res["urgency_score"],
        confidence_estimate=(
            float(ai_res["confidence_estimate"])
            if ai_res.get("confidence_estimate") is not None
            else 0.0
        ),
        safety_concerns=ai_res["safety_concerns"],
        visible_observations=ai_res["visible_observations"],
        explanation=ai_res["explanation"],
        urgency_reasoning=ai_res["urgency_reasoning"],
        recommended_action=ai_res["recommended_action"],
        limitations_note=ai_res["limitations_note"],
        raw_structured_json=ai_res["raw_structured_json"],
        created_at=now,
    )
    db.add(analysis)
    db.add(
        AuditLog(
            incident_id=inc.id,
            entity_type="incident",
            entity_ref=complaint_id,
            actor_email=current_user.email if current_user else "public_citizen",
            action="created",
            details=(
                f"Submitted {category} report in {location_label} "
                f"({len(images_for_ai)} img, {1 if video_duration is not None or video_frames_for_ai else 0} vid; priority {p_score})."
            ),
            created_at=now,
        )
    )
    db.commit()
    db.refresh(inc)
    return serialize_incident(inc, is_admin=bool(current_user and current_user.role == UserRole.ADMIN.value))
