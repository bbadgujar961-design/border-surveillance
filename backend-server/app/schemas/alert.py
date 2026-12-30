"""
=============================================================================
PYDANTIC SCHEMAS
File: app/schemas/alert.py

Request/response schemas for API validation.
=============================================================================
"""

from datetime import datetime
from typing import Optional, List, Dict, Any
from pydantic import BaseModel, Field


class AlertBase(BaseModel):
    """Base alert schema from edge node."""
    alert_id: str
    camera_id: str
    timestamp: datetime
    detected_class: str
    posture: Optional[str] = "Unknown"
    track_id: Optional[int] = None
    confidence: float
    bounding_box: List[int]  # [x1, y1, x2, y2]
    crop_image_base64: Optional[str] = None


class AlertCreate(AlertBase):
    """Schema for creating a new alert (from MQTT)."""
    threat_score: Optional[int] = 0  # Edge provides preliminary score


class AlertResponse(AlertBase):
    """Full alert response with computed threat data."""
    id: int
    threat_score: int
    threat_level: str
    score_breakdown: Dict[str, int]
    acknowledged: bool
    acknowledged_by: Optional[str] = None
    acknowledged_at: Optional[datetime] = None
    created_at: datetime

    class Config:
        from_attributes = True


class AlertAcknowledge(BaseModel):
    """Schema for acknowledging an alert."""
    acknowledged_by: str


class AlertListResponse(BaseModel):
    """Paginated alert list response."""
    total: int
    page: int
    page_size: int
    alerts: List[AlertResponse]


class CameraBase(BaseModel):
    """Camera base schema."""
    camera_id: str
    name: str
    location: Optional[str] = None
    rtsp_url: Optional[str] = None
    latitude: Optional[float] = None
    longitude: Optional[float] = None


class CameraCreate(CameraBase):
    """Schema for creating a camera."""
    pass


class CameraResponse(CameraBase):
    """Camera response schema."""
    id: int
    is_active: bool
    last_seen: Optional[datetime] = None
    created_at: datetime

    class Config:
        from_attributes = True
