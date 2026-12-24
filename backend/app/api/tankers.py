import random
from datetime import datetime, timezone
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.core.geo import resolve_area_and_locality
from app.core.rate_limit import rate_limit
from app.core.security import get_optional_user
from app.db.database import get_db
from app.db.models import AuditLog, TankerRequest, TankerStatus, User, UserRole
from app.schemas.tanker import TankerCreateRequest, TankerOut, TankerQueueResponse
from app.services.tanker_service import (
    ACTIVE_QUEUE_STATUSES,
    build_queue_positions,
    get_ordered_active_queue,
    serialize_tanker,
)

router = APIRouter(prefix="/api/tankers", tags=["Water Tankers"])


def _generate_request_id(db: Session) -> str:
    year = datetime.now(timezone.utc).year
    for _ in range(20):
        num = random.randint(2100, 9999)
        rid = f"TK-{year}-{num}"
        if not db.query(TankerRequest).filter(TankerRequest.request_id == rid).first():
            return rid
    return f"TK-{year}-{int(datetime.now(timezone.utc).timestamp()) % 100000}"


@router.post(
    "",
    response_model=TankerOut,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(rate_limit("tanker_create", 15, 60))],
)
def create_tanker_request(
    payload: TankerCreateRequest,
    current_user: Optional[User] = Depends(get_optional_user),
    db: Session = Depends(get_db),
):
    reason = (payload.priority_reason or "").strip()
    auto_priority = any(
        kw in reason.lower()
        for kw in ["hospital", "clinic", "medical", "school", "dialysis", "emergency", "elderly"]
    )
    rid = _generate_request_id(db)
    now = datetime.now(timezone.utc)

    resolved_area, resolved_locality = resolve_area_and_locality(
        payload.area, payload.locality, payload.latitude, payload.longitude
    )
    loc_label = f"{resolved_locality}, {resolved_area}" if resolved_locality != resolved_area else resolved_area

    req = TankerRequest(
        request_id=rid,
        requester_id=current_user.id if current_user else None,
        requester_name=payload.requester_name.strip(),
        phone=payload.phone.strip(),
        area=resolved_area,
        locality=resolved_locality,
        location_details=payload.location_details.strip(),
        latitude=payload.latitude,
        longitude=payload.longitude,
        quantity_gallons=payload.quantity_gallons,
        household_count=payload.household_count,
        priority_reason=reason or None,
        priority_flag=auto_priority,
        status=TankerStatus.QUEUED.value,
        is_demo_data=False,
        created_at=now,
        updated_at=now,
    )
    db.add(req)
    db.flush()
    db.add(
        AuditLog(
            entity_type="tanker",
            entity_ref=rid,
            actor_email=current_user.email if current_user else "public_citizen",
            action="tanker_requested",
            details=f"Requested {payload.quantity_gallons} gal tanker for {loc_label}.",
            created_at=now,
        )
    )
    db.commit()
    db.refresh(req)

    positions, wait_hours = build_queue_positions(db)
    return TankerOut(**serialize_tanker(req, positions, wait_hours, include_private_phone=False))


@router.get("/queue", response_model=TankerQueueResponse)
def get_tanker_queue(
    include_completed: bool = Query(default=True),
    area: Optional[str] = Query(default=None),
    locality: Optional[str] = Query(default=None),
    current_user: Optional[User] = Depends(get_optional_user),
    db: Session = Depends(get_db),
):
    is_admin = bool(current_user and current_user.role == UserRole.ADMIN.value)
    positions, wait_hours = build_queue_positions(db)
    ordered_active = get_ordered_active_queue(db)

    if area and area != "all":
        ordered_active = [r for r in ordered_active if r.area == area]
    if locality and locality != "all":
        loc_low = locality.strip().lower()
        ordered_active = [r for r in ordered_active if loc_low in (r.locality or r.area).lower()]

    items = list(ordered_active)
    completed = []
    if include_completed:
        cq = db.query(TankerRequest).filter(~TankerRequest.status.in_(ACTIVE_QUEUE_STATUSES))
        if area and area != "all":
            cq = cq.filter(TankerRequest.area == area)
        if locality and locality != "all":
            cq = cq.filter(TankerRequest.locality.ilike(f"%{locality.strip()}%"))
        completed = cq.order_by(TankerRequest.updated_at.desc()).limit(20).all()
        items.extend(completed)

    all_active = get_ordered_active_queue(db)
    total_delivered = db.query(TankerRequest).filter(TankerRequest.status == TankerStatus.DELIVERED.value).count()
    return TankerQueueResponse(
        items=[serialize_tanker(r, positions, wait_hours, include_private_phone=is_admin) for r in items],
        total_active_in_queue=len(all_active),
        total_delivered=total_delivered,
        total_gallons_pending=sum(r.quantity_gallons for r in all_active),
        demo_data_present=any(r.is_demo_data for r in items),
    )


@router.get("/track/{request_id}", response_model=TankerOut)
def track_tanker_request(
    request_id: str,
    current_user: Optional[User] = Depends(get_optional_user),
    db: Session = Depends(get_db),
):
    rid = request_id.strip().upper()
    req = db.query(TankerRequest).filter(TankerRequest.request_id == rid).first()
    if not req:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Tanker request '{rid}' was not found.",
        )
    positions, wait_hours = build_queue_positions(db)
    is_admin = bool(current_user and current_user.role == UserRole.ADMIN.value)
    return TankerOut(**serialize_tanker(req, positions, wait_hours, include_private_phone=is_admin))
