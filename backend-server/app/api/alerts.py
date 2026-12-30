"""
=============================================================================
ALERT API ROUTES
File: app/api/alerts.py

REST API endpoints for alert management.
=============================================================================
"""

from typing import List, Optional
from datetime import datetime, timedelta
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session
from sqlalchemy import desc, func

from app.core.database import get_db
from app.models.alert import Alert, Camera
from app.schemas.alert import (
    AlertResponse,
    AlertListResponse,
    AlertAcknowledge,
    CameraResponse,
)

router = APIRouter(prefix="/api/alerts", tags=["alerts"])


@router.get("/", response_model=AlertListResponse)
async def get_alerts(
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=100),
    threat_level: Optional[str] = Query(None),
    camera_id: Optional[str] = Query(None),
    start_date: Optional[datetime] = Query(None),
    end_date: Optional[datetime] = Query(None),
    acknowledged: Optional[bool] = Query(None),
    db: Session = Depends(get_db),
):
    """
    Get paginated list of alerts with optional filters.
    """
    query = db.query(Alert)

    # Apply filters
    if threat_level:
        query = query.filter(Alert.threat_level == threat_level.upper())
    
    if camera_id:
        query = query.filter(Alert.camera_id == camera_id)
    
    if start_date:
        query = query.filter(Alert.timestamp >= start_date)
    
    if end_date:
        query = query.filter(Alert.timestamp <= end_date)
    
    if acknowledged is not None:
        query = query.filter(Alert.acknowledged == acknowledged)

    # Count total
    total = query.count()

    # Paginate
    offset = (page - 1) * page_size
    alerts = query.order_by(desc(Alert.timestamp)).offset(offset).limit(page_size).all()

    return AlertListResponse(
        total=total,
        page=page,
        page_size=page_size,
        alerts=[AlertResponse.from_orm(alert) for alert in alerts],
    )


@router.get("/{alert_id}", response_model=AlertResponse)
async def get_alert(alert_id: int, db: Session = Depends(get_db)):
    """Get a single alert by ID."""
    alert = db.query(Alert).filter(Alert.id == alert_id).first()
    if not alert:
        raise HTTPException(status_code=404, detail="Alert not found")
    return AlertResponse.from_orm(alert)


@router.post("/{alert_id}/acknowledge", response_model=AlertResponse)
async def acknowledge_alert(
    alert_id: int,
    ack_data: AlertAcknowledge,
    db: Session = Depends(get_db),
):
    """
    Acknowledge an alert.
    """
    alert = db.query(Alert).filter(Alert.id == alert_id).first()
    if not alert:
        raise HTTPException(status_code=404, detail="Alert not found")
    
    alert.acknowledged = True
    alert.acknowledged_by = ack_data.acknowledged_by
    alert.acknowledged_at = datetime.utcnow()
    
    db.commit()
    db.refresh(alert)
    
    return AlertResponse.from_orm(alert)


@router.get("/stats/summary")
async def get_alert_summary(
    hours: int = Query(24, ge=1, le=168),  # Last 24 hours default, max 1 week
    db: Session = Depends(get_db),
):
    """
    Get alert statistics summary for the dashboard.
    """
    cutoff = datetime.utcnow() - timedelta(hours=hours)
    
    # Total alerts
    total = db.query(Alert).filter(Alert.timestamp >= cutoff).count()
    
    # By threat level
    by_level = (
        db.query(Alert.threat_level, func.count(Alert.id))
        .filter(Alert.timestamp >= cutoff)
        .group_by(Alert.threat_level)
        .all()
    )
    
    # By camera
    by_camera = (
        db.query(Alert.camera_id, func.count(Alert.id))
        .filter(Alert.timestamp >= cutoff)
        .group_by(Alert.camera_id)
        .order_by(desc(func.count(Alert.id)))
        .limit(10)
        .all()
    )
    
    # Unacknowledged count
    unacknowledged = (
        db.query(Alert)
        .filter(Alert.timestamp >= cutoff, Alert.acknowledged == False)
        .count()
    )
    
    return {
        "total": total,
        "unacknowledged": unacknowledged,
        "by_threat_level": {level: count for level, count in by_level},
        "by_camera": [{"camera_id": cam, "count": count} for cam, count in by_camera],
        "time_range_hours": hours,
    }


@router.get("/cameras/", response_model=List[CameraResponse])
async def get_cameras(db: Session = Depends(get_db)):
    """Get list of all registered cameras."""
    cameras = db.query(Camera).all()
    return [CameraResponse.from_orm(cam) for cam in cameras]
