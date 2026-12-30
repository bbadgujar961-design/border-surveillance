"""
=============================================================================
CORE CONFIGURATION
File: app/core/config.py

Application settings using Pydantic BaseSettings.
=============================================================================
"""

from pydantic_settings import BaseSettings
from typing import List


class Settings(BaseSettings):
    """Application configuration."""
    
    # App metadata
    APP_NAME: str = "Border Surveillance Command Center"
    VERSION: str = "1.0.0"
    DEBUG: bool = True
    
    # Database
    DATABASE_URL: str = "sqlite:///./surveillance.db"
    
    # MQTT Broker
    MQTT_BROKER_HOST: str = "localhost"
    MQTT_BROKER_PORT: int = 1883
    MQTT_TOPIC: str = "surveillance/alerts/#"
    MQTT_USERNAME: str | None = None
    MQTT_PASSWORD: str | None = None
    
    # CORS
    CORS_ORIGINS: List[str] = [
        "http://localhost:3000",
        "http://localhost:3001",
        "http://127.0.0.1:3000",
    ]
    
    # Server
    HOST: str = "0.0.0.0"
    PORT: int = 8000
    
    # WebSocket
    WS_HEARTBEAT_INTERVAL: int = 30  # seconds
    
    class Config:
        env_file = ".env"
        case_sensitive = True


settings = Settings()
