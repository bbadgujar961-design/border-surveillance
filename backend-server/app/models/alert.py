"""
=============================================================================
DATABASE MODELS
File: app/models/alert.py

SQLAlchemy ORM models for the surveillance alert system.
=============================================================================
"""

from datetime import datetime
from sqlalchemy import Column, Integer, String, Float, DateTime, Text, Boolean, JSON
from sqlalchemy.ext.declarative import declarative_base

Base = declarative_base()


class Alert(Base):
    """
    Main alert model representing a threat detection event from the edge node.
    """
    __tablename__ = "alerts"

    id = Column(Integer, primary_key=True, index=True)
    alert_id = Column(String(36), unique=True, index=True, nullable=False)  # UUID from edge
    camera_id = Column(String(100), index=True, nullable=False)
    timestamp = Column(DateTime, default=datetime.utcnow, index=True, nullable=False)
    
    # Detection metadata
    detected_class = Column(String(50), nullable=False)  # "Human" or "Vehicle"
    posture = Column(String(50), default="Unknown")  # "Upright", "Crawling", "Prone"
    track_id = Column(Integer, nullable=True)
    confidence = Column(Float, nullable=False)
    
    # Bounding box [x1, y1, x2, y2]
    bounding_box = Column(JSON, nullable=False)
    
    # Threat scoring
    threat_score = Column(Integer, nullable=False, index=True)  # 0-100
    threat_level = Column(String(20), nullable=False)  # "LOW", "MEDIUM", "HIGH", "CRITICAL"
    
    # Scoring breakdown (for transparency)
    score_class = Column(Integer, default=0)
    score_posture = Column(Integer, default=0)
    score_trajectory = Column(Integer, default=0)
    score_time = Column(Integer, default=0)
    
    # Image data (Base64 encoded JPEG)
    crop_image_base64 = Column(Text, nullable=True)
    
    # Status tracking
    acknowledged = Column(Boolean, default=False)
    acknowledged_by = Column(String(100), nullable=True)
    acknowledged_at = Column(DateTime, nullable=True)
    
    # Additional metadata
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    def to_dict(self):
        """Convert model to dictionary for JSON serialization."""
        return {
            "id": self.id,
            "alert_id": self.alert_id,
            "camera_id": self.camera_id,
            "timestamp": self.timestamp.isoformat() if self.timestamp else None,
            "detected_class": self.detected_class,
            "posture": self.posture,
            "track_id": self.track_id,
            "confidence": self.confidence,
            "bounding_box": self.bounding_box,
            "threat_score": self.threat_score,
            "threat_level": self.threat_level,
            "score_breakdown": {
                "class": self.score_class,
                "posture": self.score_posture,
                "trajectory": self.score_trajectory,
                "time": self.score_time,
            },
            "crop_image_base64": self.crop_image_base64,
            "acknowledged": self.acknowledged,
            "acknowledged_by": self.acknowledged_by,
            "acknowledged_at": self.acknowledged_at.isoformat() if self.acknowledged_at else None,
            "created_at": self.created_at.isoformat() if self.created_at else None,
        }


class Camera(Base):
    """
    Camera registry model for tracking active surveillance cameras.
    """
    __tablename__ = "cameras"

    id = Column(Integer, primary_key=True, index=True)
    camera_id = Column(String(100), unique=True, index=True, nullable=False)
    name = Column(String(200), nullable=False)
    location = Column(String(200), nullable=True)
    rtsp_url = Column(String(500), nullable=True)
    
    # GPS coordinates
    latitude = Column(Float, nullable=True)
    longitude = Column(Float, nullable=True)
    
    # Status
    is_active = Column(Boolean, default=True)
    last_seen = Column(DateTime, nullable=True)
    
    # Metadata
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    def to_dict(self):
        return {
            "id": self.id,
            "camera_id": self.camera_id,
            "name": self.name,
            "location": self.location,
            "rtsp_url": self.rtsp_url,
            "latitude": self.latitude,
            "longitude": self.longitude,
            "is_active": self.is_active,
            "last_seen": self.last_seen.isoformat() if self.last_seen else None,
            "created_at": self.created_at.isoformat() if self.created_at else None,
        }
