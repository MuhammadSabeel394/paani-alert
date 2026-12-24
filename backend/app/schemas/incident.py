from datetime import datetime
from typing import List, Literal, Optional

from pydantic import BaseModel, Field

from app.db.models import IncidentCategory, IncidentStatus, SeverityLevel


class IncidentAttachmentOut(BaseModel):
    id: int
    attachment_type: str
    url: str
    thumbnail_url: Optional[str] = None
    original_filename: str
    file_size_bytes: int
    mime_type: str
    duration_seconds: Optional[float] = None
    ai_metadata: Optional[dict] = None
    created_at: datetime


class AIAnalysisOut(BaseModel):
    ai_source: str  # "gemini" | "groq_text" | "fallback_heuristic"
    provider_label: str = "Gemini Vision"  # "Gemini Vision" | "Groq Text Fallback" | "Heuristic Fallback"
    model_name: str
    analysis_mode: str = "image"  # image | video_frames | mixed | text_only
    analysis_status: str = "succeeded"  # succeeded | partial | failed
    vision_available: bool = False
    vision_status: str = "not_applicable"  # succeeded | unavailable | not_applicable
    visual_inspection_status: str = "Not performed"
    visually_verified: bool = False
    subcategory: Optional[str] = None
    frames_analyzed: Optional[int] = None
    video_duration_seconds: Optional[float] = None
    water_problem_detected: bool
    citizen_category: Optional[str] = None
    detected_category: str
    category_mismatch: bool = False
    category_mismatch_status: str = "not_evaluated"
    category_mismatch_label: Optional[str] = None
    severity_category: str
    urgency_score: int = Field(ge=0, le=100)
    confidence_estimate: Optional[float] = Field(default=None, ge=0.0, le=1.0)
    confidence_is_validated: bool = False
    confidence_note: str = "AI-assisted estimate only — requires human verification."
    # Strictly separated evidence vs citizen description vs AI inferences
    observed_evidence: List[str] = []
    user_reported_context: Optional[str] = None
    ai_inferences: List[str] = []
    # Kept for backward compatibility
    safety_concerns: List[str] = []
    visible_observations: List[str] = []
    explanation: str
    urgency_reasoning: str
    recommended_action: str
    limitations_note: str
    human_verification_required: bool = True
    error_code: Optional[str] = None  # quota_exceeded | temporarily_unavailable | timeout | auth_error | model_not_found | api_error
    error_detail: Optional[str] = None
    disclaimer: str = "AI-assisted estimate only — admin verification is required before confirmed severity or dispatch."

    model_config = {"from_attributes": True}


class DuplicateCandidateOut(BaseModel):
    complaint_id: str
    title: str
    area: str
    locality: Optional[str] = None
    category: str
    status: str
    distance_meters: float
    text_similarity: float
    combined_score: float
    gemini_verdict: Optional[str] = None
    reason: str


class PriorityBreakdownOut(BaseModel):
    total_score: float
    tier: str
    components: dict
    formula_note: str


class IncidentOut(BaseModel):
    id: int
    complaint_id: str
    title: str
    description: str
    category: str
    citizen_category: str
    ai_detected_category: Optional[str] = None
    category_mismatch: bool = False
    category_mismatch_status: str = "not_evaluated"
    category_mismatch_label: Optional[str] = None
    category_review_decision: Optional[str] = None
    category_reviewed_by: Optional[str] = None
    category_reviewed_at: Optional[datetime] = None
    category_review_note: Optional[str] = None
    status: str
    area: str
    locality: Optional[str] = None
    place_name: Optional[str] = None
    address_hint: Optional[str] = None
    latitude: float
    longitude: float
    location_masked: bool = False
    location_source: str
    photo_url: Optional[str] = None
    attachments: List[IncidentAttachmentOut] = []
    reporter_name: Optional[str] = None
    affected_people_estimate: int
    urgency_level: str
    urgency_score: int
    priority_score: float
    priority_breakdown: Optional[dict] = None
    possible_duplicate_of: Optional[str] = None
    duplicate_confidence: Optional[float] = None
    duplicate_warning: Optional[str] = None
    related_reports_count: int
    is_verified: bool
    human_verification_status: str = "Pending Review"
    verified_at: Optional[datetime] = None
    verified_by: Optional[str] = None
    admin_notes: Optional[str] = None
    is_demo_data: bool
    created_at: datetime
    updated_at: datetime
    resolved_at: Optional[datetime] = None
    ai_analysis: Optional[AIAnalysisOut] = None


class IncidentListResponse(BaseModel):
    items: List[IncidentOut]
    total: int
    demo_data_present: bool


class IncidentAdminUpdate(BaseModel):
    status: Optional[IncidentStatus] = None
    is_verified: Optional[bool] = None
    urgency_level: Optional[SeverityLevel] = None
    admin_notes: Optional[str] = Field(default=None, max_length=2000)
    category_decision: Optional[Literal["confirm_ai", "reject_ai"]] = None
    category_review_note: Optional[str] = Field(default=None, max_length=1000)


class IncidentSummaryResponse(BaseModel):
    ai_source: str
    provider_label: str = "Heuristic Fallback"
    model_name: str
    incident_count_analyzed: int
    summary_text: str
    hotspots: List[dict]
    key_recommendations: List[str]
    generated_at: datetime
    disclaimer: str = "Generated exclusively from current database records."


class AuditLogOut(BaseModel):
    id: int
    entity_type: str
    entity_ref: str
    actor_email: str
    action: str
    details: str
    created_at: datetime

    model_config = {"from_attributes": True}
