from datetime import datetime
from typing import List, Optional

from pydantic import BaseModel, Field

from app.db.models import TankerStatus


class TankerCreateRequest(BaseModel):
    requester_name: str = Field(min_length=2, max_length=120)
    phone: str = Field(min_length=7, max_length=32)
    area: str = Field(min_length=2, max_length=100)
    locality: Optional[str] = Field(default=None, max_length=160)
    location_details: str = Field(min_length=5, max_length=260)
    latitude: Optional[float] = Field(default=None, ge=-90, le=90)
    longitude: Optional[float] = Field(default=None, ge=-180, le=180)
    quantity_gallons: int = Field(ge=500, le=10000)
    household_count: int = Field(default=1, ge=1, le=500)
    priority_reason: Optional[str] = Field(default=None, max_length=200)


class TankerOut(BaseModel):
    id: int
    request_id: str
    requester_name: str
    phone_masked: str
    phone: Optional[str] = None
    area: str
    locality: Optional[str] = None
    location_details: str
    latitude: Optional[float] = None
    longitude: Optional[float] = None
    quantity_gallons: int
    household_count: int
    priority_reason: Optional[str] = None
    priority_flag: bool
    status: str
    queue_position: Optional[int] = None
    estimated_wait_hours: Optional[float] = None
    assigned_tanker_code: Optional[str] = None
    admin_notes: Optional[str] = None
    estimated_delivery_at: Optional[datetime] = None
    delivered_at: Optional[datetime] = None
    is_demo_data: bool
    created_at: datetime
    updated_at: datetime


class TankerQueueResponse(BaseModel):
    items: List[TankerOut]
    total_active_in_queue: int
    total_delivered: int
    total_gallons_pending: int
    demo_data_present: bool


class TankerAdminUpdate(BaseModel):
    status: Optional[TankerStatus] = None
    assigned_tanker_code: Optional[str] = Field(default=None, max_length=40)
    admin_notes: Optional[str] = Field(default=None, max_length=1500)
    priority_flag: Optional[bool] = None
    estimated_delivery_hours: Optional[float] = Field(default=None, ge=0.5, le=168)
