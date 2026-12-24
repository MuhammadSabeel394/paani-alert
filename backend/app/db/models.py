import enum
from datetime import datetime, timezone
from typing import Optional

from sqlalchemy import (
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    JSON,
    String,
    Text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.database import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class UserRole(str, enum.Enum):
    CITIZEN = "citizen"
    ADMIN = "admin"


class IncidentCategory(str, enum.Enum):
    WATER_LEAKAGE = "water_leakage"
    FLOODED_STREET = "flooded_street"
    WATER_ACCUMULATION = "water_accumulation"
    BROKEN_PIPELINE = "broken_pipeline"
    OTHER_WATER_ISSUE = "other_water_issue"


class IncidentStatus(str, enum.Enum):
    NEW = "new"
    IN_PROGRESS = "in_progress"
    FIXED = "fixed"


class SeverityLevel(str, enum.Enum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    CRITICAL = "critical"


class TankerStatus(str, enum.Enum):
    QUEUED = "queued"
    APPROVED = "approved"
    DISPATCHED = "dispatched"
    DELIVERED = "delivered"
    CANCELLED = "cancelled"


class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    full_name: Mapped[str] = mapped_column(String(120), nullable=False)
    email: Mapped[str] = mapped_column(String(180), unique=True, index=True, nullable=False)
    phone: Mapped[Optional[str]] = mapped_column(String(32), nullable=True)
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    role: Mapped[str] = mapped_column(String(20), default=UserRole.CITIZEN.value, nullable=False, index=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

    incidents: Mapped[list["Incident"]] = relationship("Incident", back_populates="reporter")
    tanker_requests: Mapped[list["TankerRequest"]] = relationship("TankerRequest", back_populates="requester")


class Incident(Base):
    __tablename__ = "incidents"
    __table_args__ = (
        Index("idx_incidents_status_cat", "status", "category"),
        Index("idx_incidents_area_created", "area", "created_at"),
        Index("idx_incidents_area_locality", "area", "locality"),
        Index("idx_incidents_coords", "latitude", "longitude"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    complaint_id: Mapped[str] = mapped_column(String(32), unique=True, index=True, nullable=False)

    title: Mapped[str] = mapped_column(String(160), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    category: Mapped[str] = mapped_column(String(40), nullable=False, index=True)
    # Immutable original category submitted by the citizen (preserved even if admin confirms AI category)
    citizen_category: Mapped[Optional[str]] = mapped_column(String(40), nullable=True, index=True)
    status: Mapped[str] = mapped_column(String(24), default=IncidentStatus.NEW.value, nullable=False, index=True)

    # Location & privacy
    area: Mapped[str] = mapped_column(String(100), nullable=False, index=True)
    locality: Mapped[Optional[str]] = mapped_column(String(160), nullable=True, index=True)
    place_name: Mapped[Optional[str]] = mapped_column(String(200), nullable=True, index=True)
    address_hint: Mapped[Optional[str]] = mapped_column(String(240), nullable=True)
    latitude: Mapped[float] = mapped_column(Float, nullable=False)
    longitude: Mapped[float] = mapped_column(Float, nullable=False)
    location_source: Mapped[str] = mapped_column(String(20), default="map_pin", nullable=False)
    hide_exact_location: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)

    # Photo
    photo_filename: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    photo_mime_type: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)

    # Reporter (optional for anonymous civic reporting)
    reporter_id: Mapped[Optional[int]] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    reporter_name: Mapped[Optional[str]] = mapped_column(String(120), nullable=True)
    reporter_contact: Mapped[Optional[str]] = mapped_column(String(120), nullable=True)
    affected_people_estimate: Mapped[int] = mapped_column(Integer, default=10, nullable=False)

    # Priority & Urgency
    urgency_level: Mapped[str] = mapped_column(String(20), default=SeverityLevel.MEDIUM.value, nullable=False, index=True)
    urgency_score: Mapped[int] = mapped_column(Integer, default=50, nullable=False)
    priority_score: Mapped[float] = mapped_column(Float, default=50.0, nullable=False, index=True)
    priority_breakdown: Mapped[Optional[dict]] = mapped_column(JSON, nullable=True)

    # Duplicate tracking
    possible_duplicate_of: Mapped[Optional[str]] = mapped_column(String(32), nullable=True)
    duplicate_confidence: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    duplicate_warning: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    related_reports_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)

    # Verification & Admin
    is_verified: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    verified_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    verified_by: Mapped[Optional[str]] = mapped_column(String(120), nullable=True)
    admin_notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    # AI Category Mismatch Detection & Admin Review Audit
    category_mismatch: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False, index=True)
    category_mismatch_status: Mapped[str] = mapped_column(String(32), default="not_evaluated", nullable=False, index=True)
    category_review_decision: Mapped[Optional[str]] = mapped_column(String(32), nullable=True)  # confirmed_ai | rejected_ai
    category_reviewed_by: Mapped[Optional[str]] = mapped_column(String(120), nullable=True)
    category_reviewed_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    category_review_note: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    # Evaluation marker
    is_demo_data: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False, index=True)

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False, index=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)
    resolved_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)

    reporter: Mapped[Optional["User"]] = relationship("User", back_populates="incidents")
    ai_analysis: Mapped[Optional["AIAnalysis"]] = relationship(
        "AIAnalysis", back_populates="incident", uselist=False, cascade="all, delete-orphan"
    )
    audit_logs: Mapped[list["AuditLog"]] = relationship(
        "AuditLog", back_populates="incident", cascade="all, delete-orphan"
    )
    attachments: Mapped[list["IncidentAttachment"]] = relationship(
        "IncidentAttachment", back_populates="incident", cascade="all, delete-orphan"
    )


class IncidentAttachment(Base):
    __tablename__ = "incident_attachments"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    incident_id: Mapped[int] = mapped_column(
        ForeignKey("incidents.id", ondelete="CASCADE"), nullable=False, index=True
    )
    attachment_type: Mapped[str] = mapped_column(String(20), nullable=False)  # "image" | "video"
    file_path: Mapped[str] = mapped_column(String(255), nullable=False)  # stored filename inside uploads/
    original_filename: Mapped[str] = mapped_column(String(255), nullable=False)
    file_size_bytes: Mapped[int] = mapped_column(Integer, nullable=False)
    mime_type: Mapped[str] = mapped_column(String(80), nullable=False)
    duration_seconds: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    thumbnail_filename: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    ai_metadata: Mapped[Optional[dict]] = mapped_column(JSON, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

    incident: Mapped["Incident"] = relationship("Incident", back_populates="attachments")


class AIAnalysis(Base):
    __tablename__ = "ai_analyses"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    incident_id: Mapped[int] = mapped_column(
        ForeignKey("incidents.id", ondelete="CASCADE"), unique=True, nullable=False
    )

    ai_source: Mapped[str] = mapped_column(String(40), nullable=False)  # "gemini" | "fallback_heuristic"
    model_name: Mapped[str] = mapped_column(String(80), nullable=False)
    analysis_mode: Mapped[str] = mapped_column(String(32), default="image", nullable=False)  # image | video_frames | mixed | text_only
    analysis_status: Mapped[str] = mapped_column(String(24), default="succeeded", nullable=False)  # succeeded | partial | failed
    subcategory: Mapped[Optional[str]] = mapped_column(String(80), nullable=True)
    frames_analyzed: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    video_duration_seconds: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    water_problem_detected: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    detected_category: Mapped[str] = mapped_column(String(40), nullable=False)
    severity_category: Mapped[str] = mapped_column(String(20), nullable=False)
    urgency_score: Mapped[int] = mapped_column(Integer, nullable=False)
    confidence_estimate: Mapped[float] = mapped_column(Float, nullable=False)

    safety_concerns: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    visible_observations: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    explanation: Mapped[str] = mapped_column(Text, nullable=False)
    urgency_reasoning: Mapped[str] = mapped_column(Text, nullable=False)
    recommended_action: Mapped[str] = mapped_column(Text, nullable=False)
    limitations_note: Mapped[str] = mapped_column(Text, nullable=False)
    raw_structured_json: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

    incident: Mapped["Incident"] = relationship("Incident", back_populates="ai_analysis")


class TankerRequest(Base):
    __tablename__ = "tanker_requests"
    __table_args__ = (
        Index("idx_tanker_status_created", "status", "created_at"),
        Index("idx_tanker_area", "area"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    request_id: Mapped[str] = mapped_column(String(32), unique=True, index=True, nullable=False)

    requester_id: Mapped[Optional[int]] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    requester_name: Mapped[str] = mapped_column(String(120), nullable=False)
    phone: Mapped[str] = mapped_column(String(32), nullable=False)
    area: Mapped[str] = mapped_column(String(100), nullable=False)
    locality: Mapped[Optional[str]] = mapped_column(String(160), nullable=True, index=True)
    location_details: Mapped[str] = mapped_column(String(260), nullable=False)
    latitude: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    longitude: Mapped[Optional[float]] = mapped_column(Float, nullable=True)

    quantity_gallons: Mapped[int] = mapped_column(Integer, nullable=False)
    household_count: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    priority_reason: Mapped[Optional[str]] = mapped_column(String(200), nullable=True)
    priority_flag: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)

    status: Mapped[str] = mapped_column(String(24), default=TankerStatus.QUEUED.value, nullable=False, index=True)
    assigned_tanker_code: Mapped[Optional[str]] = mapped_column(String(40), nullable=True)
    admin_notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    estimated_delivery_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    delivered_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)

    is_demo_data: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False, index=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)

    requester: Mapped[Optional["User"]] = relationship("User", back_populates="tanker_requests")


class AuditLog(Base):
    __tablename__ = "audit_logs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    incident_id: Mapped[Optional[int]] = mapped_column(ForeignKey("incidents.id", ondelete="CASCADE"), nullable=True)
    entity_type: Mapped[str] = mapped_column(String(32), nullable=False)  # incident | tanker
    entity_ref: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    actor_email: Mapped[str] = mapped_column(String(180), nullable=False)
    action: Mapped[str] = mapped_column(String(64), nullable=False)
    details: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

    incident: Mapped[Optional["Incident"]] = relationship("Incident", back_populates="audit_logs")
