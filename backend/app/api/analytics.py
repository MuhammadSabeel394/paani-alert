from collections import defaultdict
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.db.database import get_db
from app.db.models import Incident, IncidentStatus, TankerRequest, TankerStatus
from app.schemas.analytics import (
    AnalyticsResponse,
    AreaStat,
    CountPoint,
    DailyTrendPoint,
    LocalityStat,
    TankerAreaDemand,
)

router = APIRouter(prefix="/api/analytics", tags=["Analytics"])


@router.get("", response_model=AnalyticsResponse)
def get_analytics(db: Session = Depends(get_db)):
    incidents = db.query(Incident).all()
    tankers = db.query(TankerRequest).all()

    area_map = defaultdict(lambda: {"total": 0, "new": 0, "in_progress": 0, "fixed": 0, "prio_sum": 0.0})
    locality_map = defaultdict(lambda: {"area": "", "total": 0, "new": 0, "in_progress": 0, "fixed": 0, "prio_sum": 0.0})
    cat_map = defaultdict(int)
    status_map = {"new": 0, "in_progress": 0, "fixed": 0}
    urgency_map = {"low": 0, "medium": 0, "high": 0, "critical": 0}

    resolution_hours = []
    for inc in incidents:
        a = area_map[inc.area]
        a["total"] += 1
        a[inc.status] = a.get(inc.status, 0) + 1
        a["prio_sum"] += inc.priority_score

        loc_name = inc.locality or inc.area
        loc = locality_map[(loc_name, inc.area)]
        loc["area"] = inc.area
        loc["total"] += 1
        loc[inc.status] = loc.get(inc.status, 0) + 1
        loc["prio_sum"] += inc.priority_score
        cat_map[inc.category] += 1
        status_map[inc.status] = status_map.get(inc.status, 0) + 1
        urgency_map[inc.urgency_level] = urgency_map.get(inc.urgency_level, 0) + 1

        if inc.status == IncidentStatus.FIXED.value and inc.resolved_at and inc.created_at:
            c = inc.created_at if inc.created_at.tzinfo else inc.created_at.replace(tzinfo=timezone.utc)
            r = inc.resolved_at if inc.resolved_at.tzinfo else inc.resolved_at.replace(tzinfo=timezone.utc)
            resolution_hours.append(max(0.0, (r - c).total_seconds() / 3600.0))

    by_area = sorted(
        [
            AreaStat(
                area=area,
                total=vals["total"],
                new=vals["new"],
                in_progress=vals["in_progress"],
                fixed=vals["fixed"],
                avg_priority=round(vals["prio_sum"] / max(1, vals["total"]), 1),
            )
            for area, vals in area_map.items()
        ],
        key=lambda x: x.total,
        reverse=True,
    )

    by_locality = sorted(
        [
            LocalityStat(
                locality=loc_name,
                area=vals["area"],
                total=vals["total"],
                new=vals["new"],
                in_progress=vals["in_progress"],
                fixed=vals["fixed"],
                avg_priority=round(vals["prio_sum"] / max(1, vals["total"]), 1),
            )
            for (loc_name, _area), vals in locality_map.items()
        ],
        key=lambda x: x.total,
        reverse=True,
    )

    by_category = sorted(
        [CountPoint(label=k, count=v) for k, v in cat_map.items()],
        key=lambda x: x.count,
        reverse=True,
    )
    by_status = [CountPoint(label=k, count=status_map.get(k, 0)) for k in ("new", "in_progress", "fixed")]
    by_urgency = [CountPoint(label=k, count=urgency_map.get(k, 0)) for k in ("critical", "high", "medium", "low")]

    # Last 7 days trend strictly from DB timestamps
    today = datetime.now(timezone.utc).date()
    days = [today - timedelta(days=i) for i in range(6, -1, -1)]
    daily_trend = []
    for d in days:
        reported_cnt = sum(1 for i in incidents if i.created_at.date() == d)
        resolved_cnt = sum(1 for i in incidents if i.resolved_at and i.resolved_at.date() == d)
        daily_trend.append(DailyTrendPoint(date=d.strftime("%b %d"), reported=reported_cnt, resolved=resolved_cnt))

    # Tanker demand by area
    td_map = defaultdict(lambda: {"requests": 0, "gallons": 0})
    for t in tankers:
        if t.status != TankerStatus.CANCELLED.value:
            td_map[t.area]["requests"] += 1
            td_map[t.area]["gallons"] += t.quantity_gallons
    tanker_demand = sorted(
        [TankerAreaDemand(area=area, requests=v["requests"], gallons=v["gallons"]) for area, v in td_map.items()],
        key=lambda x: x.gallons,
        reverse=True,
    )

    avg_res = round(sum(resolution_hours) / len(resolution_hours), 1) if resolution_hours else 0.0
    active_tankers = sum(1 for t in tankers if t.status in ("queued", "approved", "dispatched"))
    demo_count = sum(1 for i in incidents if i.is_demo_data)

    return AnalyticsResponse(
        totals={
            "total_reports": len(incidents),
            "new_reports": status_map["new"],
            "in_progress_reports": status_map["in_progress"],
            "fixed_reports": status_map["fixed"],
            "verified_reports": sum(1 for i in incidents if i.is_verified),
            "duplicate_warnings": sum(1 for i in incidents if i.possible_duplicate_of),
            "total_tanker_requests": len(tankers),
            "active_tanker_queue": active_tankers,
            "delivered_tankers": sum(1 for t in tankers if t.status == TankerStatus.DELIVERED.value),
            "total_gallons_requested": sum(t.quantity_gallons for t in tankers if t.status != TankerStatus.CANCELLED.value),
        },
        by_area=by_area,
        by_locality=by_locality,
        by_category=by_category,
        by_status=by_status,
        by_urgency=by_urgency,
        daily_trend=daily_trend,
        tanker_demand_by_area=tanker_demand,
        avg_resolution_hours=avg_res,
        demo_data_count=demo_count,
        data_note=(
            "All metrics are computed live from database records. "
            "No predictive flood forecasting is claimed without validated historical hydrological datasets."
        ),
    )
