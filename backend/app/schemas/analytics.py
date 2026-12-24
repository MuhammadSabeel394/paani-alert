from typing import List

from pydantic import BaseModel


class CountPoint(BaseModel):
    label: str
    count: int


class AreaStat(BaseModel):
    area: str
    total: int
    new: int
    in_progress: int
    fixed: int
    avg_priority: float


class LocalityStat(BaseModel):
    locality: str
    area: str
    total: int
    new: int
    in_progress: int
    fixed: int
    avg_priority: float


class DailyTrendPoint(BaseModel):
    date: str
    reported: int
    resolved: int


class TankerAreaDemand(BaseModel):
    area: str
    requests: int
    gallons: int


class AnalyticsResponse(BaseModel):
    totals: dict
    by_area: List[AreaStat]
    by_locality: List[LocalityStat] = []
    by_category: List[CountPoint]
    by_status: List[CountPoint]
    by_urgency: List[CountPoint]
    daily_trend: List[DailyTrendPoint]
    tanker_demand_by_area: List[TankerAreaDemand]
    avg_resolution_hours: float
    demo_data_count: int
    data_note: str
