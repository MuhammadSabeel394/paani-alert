from typing import Dict, List, Tuple

from sqlalchemy.orm import Session

from app.db.models import TankerRequest, TankerStatus

ACTIVE_QUEUE_STATUSES = [
    TankerStatus.QUEUED.value,
    TankerStatus.APPROVED.value,
    TankerStatus.DISPATCHED.value,
]


def mask_phone(phone: str) -> str:
    digits = phone.strip()
    if len(digits) <= 4:
        return "****"
    return f"{digits[:3]}****{digits[-3:]}"


def get_ordered_active_queue(db: Session) -> List[TankerRequest]:
    """
    Order active tanker requests transparently:
    1. Dispatched / Approved come before Queued.
    2. Priority-flagged requests (e.g., medical/school/critical shortage) precede standard requests.
    3. Earliest submitted (FIFO) wins ties.
    """
    status_rank = {
        TankerStatus.DISPATCHED.value: 0,
        TankerStatus.APPROVED.value: 1,
        TankerStatus.QUEUED.value: 2,
    }
    active = (
        db.query(TankerRequest)
        .filter(TankerRequest.status.in_(ACTIVE_QUEUE_STATUSES))
        .all()
    )
    active.sort(
        key=lambda r: (
            status_rank.get(r.status, 3),
            0 if r.priority_flag else 1,
            r.created_at,
            r.id,
        )
    )
    return active


def build_queue_positions(db: Session) -> Tuple[Dict[int, int], Dict[int, float]]:
    """
    Return ({request_db_id: 1-based queue position}, {request_db_id: est_wait_hours}).
    """
    ordered = get_ordered_active_queue(db)
    positions: Dict[int, int] = {}
    wait_hours: Dict[int, float] = {}
    for idx, req in enumerate(ordered, start=1):
        positions[req.id] = idx
        if req.status == TankerStatus.DISPATCHED.value:
            wait_hours[req.id] = 1.0
        else:
            # Conservative illustrative dispatch cadence: ~1.5 hours per slot
            wait_hours[req.id] = round(max(1.5, idx * 1.5), 1)
    return positions, wait_hours


def serialize_tanker(
    req: TankerRequest,
    positions: Dict[int, int],
    wait_hours: Dict[int, float],
    *,
    include_private_phone: bool = False,
) -> dict:
    return {
        "id": req.id,
        "request_id": req.request_id,
        "requester_name": req.requester_name,
        "phone_masked": mask_phone(req.phone),
        "phone": req.phone if include_private_phone else None,
        "area": req.area,
        "locality": req.locality or req.area,
        "location_details": req.location_details,
        "latitude": req.latitude,
        "longitude": req.longitude,
        "quantity_gallons": req.quantity_gallons,
        "household_count": req.household_count,
        "priority_reason": req.priority_reason,
        "priority_flag": req.priority_flag,
        "status": req.status,
        "queue_position": positions.get(req.id),
        "estimated_wait_hours": wait_hours.get(req.id),
        "assigned_tanker_code": req.assigned_tanker_code,
        "admin_notes": req.admin_notes,
        "estimated_delivery_at": req.estimated_delivery_at,
        "delivered_at": req.delivered_at,
        "is_demo_data": req.is_demo_data,
        "created_at": req.created_at,
        "updated_at": req.updated_at,
    }
