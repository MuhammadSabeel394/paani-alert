from datetime import datetime, timedelta, timezone
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.api.incidents import serialize_incident
from app.core.security import require_admin
from app.db.database import get_db
from app.db.models import AuditLog, Incident, IncidentStatus, TankerRequest, TankerStatus, User
from app.schemas.incident import AuditLogOut, IncidentAdminUpdate, IncidentOut, IncidentSummaryResponse
from app.schemas.tanker import TankerAdminUpdate, TankerOut
from app.services.gemini_service import generate_admin_summary
from app.services.tanker_service import build_queue_positions, serialize_tanker

router = APIRouter(prefix="/api/admin", tags=["Administration"], dependencies=[Depends(require_admin)])


@router.get("/overview")
def admin_overview(
    area: Optional[str] = Query(default=None),
    locality: Optional[str] = Query(default=None),
    category: Optional[str] = Query(default=None),
    severity: Optional[str] = Query(default=None),
    status_filter: Optional[str] = Query(default=None, alias="status"),
    mismatch_status: Optional[str] = Query(default=None),
    db: Session = Depends(get_db),
):
    all_incidents = db.query(Incident).order_by(Incident.priority_score.desc(), Incident.created_at.desc()).all()
    incidents = all_incidents
    if area and area != "all":
        incidents = [i for i in incidents if i.area == area]
    if locality and locality != "all":
        loc_low = locality.strip().lower()
        incidents = [
            i for i in incidents
            if loc_low in (i.locality or i.area).lower() or loc_low in (i.place_name or "").lower()
        ]
    if category and category != "all":
        incidents = [i for i in incidents if i.category == category]
    if severity and severity != "all":
        incidents = [i for i in incidents if i.urgency_level == severity]
    if status_filter and status_filter != "all":
        incidents = [i for i in incidents if i.status == status_filter]
    if mismatch_status and mismatch_status != "all":
        if mismatch_status == "any_mismatch":
            incidents = [i for i in incidents if bool(i.category_mismatch)]
        else:
            incidents = [i for i in incidents if (i.category_mismatch_status or "not_evaluated") == mismatch_status]

    tankers = db.query(TankerRequest).order_by(TankerRequest.created_at.desc()).all()
    positions, wait_hours = build_queue_positions(db)
    logs = db.query(AuditLog).order_by(AuditLog.created_at.desc()).limit(25).all()

    return {
        "counts": {
            "total_incidents": len(all_incidents),
            "filtered_incidents": len(incidents),
            "new": sum(1 for i in all_incidents if i.status == IncidentStatus.NEW.value),
            "in_progress": sum(1 for i in all_incidents if i.status == IncidentStatus.IN_PROGRESS.value),
            "fixed": sum(1 for i in all_incidents if i.status == IncidentStatus.FIXED.value),
            "unverified": sum(1 for i in all_incidents if not i.is_verified),
            "duplicate_warnings": sum(1 for i in all_incidents if i.possible_duplicate_of),
            "category_mismatches": sum(
                1 for i in all_incidents if (i.category_mismatch_status or "") == "mismatch_pending"
            ),
            "active_tankers": len(positions),
            "delivered_tankers": sum(1 for t in tankers if t.status == TankerStatus.DELIVERED.value),
        },
        "incidents": [serialize_incident(i, is_admin=True) for i in incidents],
        "tankers": [serialize_tanker(t, positions, wait_hours, include_private_phone=True) for t in tankers],
        "audit_logs": [AuditLogOut.model_validate(l) for l in logs],
    }


@router.patch("/incidents/{complaint_id}", response_model=IncidentOut)
def update_incident_admin(
    complaint_id: str,
    payload: IncidentAdminUpdate,
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    cid = complaint_id.strip().upper()
    inc = db.query(Incident).filter(Incident.complaint_id == cid).first()
    if not inc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Incident '{cid}' not found.")

    changes = []
    now = datetime.now(timezone.utc)
    if payload.status is not None and payload.status.value != inc.status:
        old = inc.status
        inc.status = payload.status.value
        if inc.status == IncidentStatus.FIXED.value and inc.resolved_at is None:
            inc.resolved_at = now
        elif inc.status != IncidentStatus.FIXED.value:
            inc.resolved_at = None
        changes.append(f"status: {old} -> {inc.status}")

    if payload.is_verified is not None and payload.is_verified != inc.is_verified:
        inc.is_verified = payload.is_verified
        inc.verified_at = now if payload.is_verified else None
        inc.verified_by = admin.email if payload.is_verified else None
        changes.append(f"verified: {payload.is_verified}")

    if payload.urgency_level is not None and payload.urgency_level.value != inc.urgency_level:
        old_u = inc.urgency_level
        inc.urgency_level = payload.urgency_level.value
        changes.append(f"urgency: {old_u} -> {inc.urgency_level}")

    if payload.admin_notes is not None:
        inc.admin_notes = payload.admin_notes.strip() or None
        changes.append("updated admin notes")

    # Explicit admin category review decision (confirm or reject AI-suggested category)
    # NEVER overwrites inc.citizen_category or the original inc.ai_analysis record!
    # NEVER auto-dispatches teams or alters incident status!
    audit_action = "admin_update"
    if payload.category_decision is not None:
        if not inc.ai_analysis:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="No AI assessment exists for this incident to confirm or reject.",
            )
        orig_citizen = inc.citizen_category or inc.category
        ai_cat = inc.ai_analysis.detected_category
        review_note = (payload.category_review_note or "").strip() or None
        inc.category_reviewed_by = admin.email
        inc.category_reviewed_at = now
        inc.category_review_note = review_note

        if payload.category_decision == "confirm_ai":
            inc.category = ai_cat
            inc.category_review_decision = "confirmed_ai"
            inc.category_mismatch_status = "ai_confirmed"
            audit_action = "category_review_confirm_ai"
            changes.append(
                f"confirmed AI category '{ai_cat}' (original citizen category '{orig_citizen}' preserved; AI assessment preserved for audit; no auto-dispatch)"
            )
        elif payload.category_decision == "reject_ai":
            inc.category = orig_citizen
            inc.category_review_decision = "rejected_ai"
            inc.category_mismatch_status = "ai_rejected"
            audit_action = "category_review_reject_ai"
            changes.append(
                f"rejected AI category '{ai_cat}' and kept citizen category '{orig_citizen}' (original AI assessment preserved for audit; no auto-dispatch)"
            )
        if review_note:
            changes.append(f"review note: {review_note}")

    inc.updated_at = now
    if changes:
        db.add(
            AuditLog(
                incident_id=inc.id,
                entity_type="incident",
                entity_ref=cid,
                actor_email=admin.email,
                action=audit_action,
                details="; ".join(changes),
                created_at=now,
            )
        )
    db.commit()
    db.refresh(inc)
    return serialize_incident(inc, is_admin=True)


@router.patch("/tankers/{request_id}", response_model=TankerOut)
def update_tanker_admin(
    request_id: str,
    payload: TankerAdminUpdate,
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    rid = request_id.strip().upper()
    req = db.query(TankerRequest).filter(TankerRequest.request_id == rid).first()
    if not req:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Tanker request '{rid}' not found.")

    changes = []
    now = datetime.now(timezone.utc)
    if payload.status is not None and payload.status.value != req.status:
        old = req.status
        req.status = payload.status.value
        if req.status == TankerStatus.DELIVERED.value and req.delivered_at is None:
            req.delivered_at = now
        elif req.status != TankerStatus.DELIVERED.value:
            req.delivered_at = None
        changes.append(f"status: {old} -> {req.status}")

    if payload.assigned_tanker_code is not None:
        req.assigned_tanker_code = payload.assigned_tanker_code.strip() or None
        changes.append(f"tanker: {req.assigned_tanker_code or 'unassigned'}")

    if payload.priority_flag is not None and payload.priority_flag != req.priority_flag:
        req.priority_flag = payload.priority_flag
        changes.append(f"priority_flag: {payload.priority_flag}")

    if payload.admin_notes is not None:
        req.admin_notes = payload.admin_notes.strip() or None
        changes.append("updated admin notes")

    if payload.estimated_delivery_hours is not None:
        req.estimated_delivery_at = now + timedelta(hours=payload.estimated_delivery_hours)
        changes.append(f"eta: +{payload.estimated_delivery_hours}h")

    req.updated_at = now
    if changes:
        db.add(
            AuditLog(
                entity_type="tanker",
                entity_ref=rid,
                actor_email=admin.email,
                action="tanker_admin_update",
                details="; ".join(changes),
                created_at=now,
            )
        )
    db.commit()
    db.refresh(req)

    positions, wait_hours = build_queue_positions(db)
    return TankerOut(**serialize_tanker(req, positions, wait_hours, include_private_phone=True))


@router.get("/ai-summary", response_model=IncidentSummaryResponse)
def admin_ai_summary(db: Session = Depends(get_db)):
    incidents = db.query(Incident).order_by(Incident.created_at.desc()).all()
    data = generate_admin_summary(db, incidents)
    return IncidentSummaryResponse(**data)


@router.get("/audit-logs", response_model=List[AuditLogOut])
def admin_audit_logs(db: Session = Depends(get_db)):
    logs = db.query(AuditLog).order_by(AuditLog.created_at.desc()).limit(100).all()
    return [AuditLogOut.model_validate(l) for l in logs]
