"""
=============================================================================
MAIN FASTAPI APPLICATION
File: app/main.py

FastAPI application entry point with:
- CORS configuration
- MQTT consumer lifecycle management
- API routes
- WebSocket endpoint
=============================================================================
"""

import asyncio
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.core.config import settings
from app.core.database import init_db
from app.api import alerts, websocket, video
from app.services.mqtt_consumer import get_mqtt_consumer

# Configure logging
logging.basicConfig(
    level=logging.INFO if not settings.DEBUG else logging.DEBUG,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
)
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """
    Application lifespan manager.
    
    Startup:
    - Initialize database
    - Start MQTT consumer
    
    Shutdown:
    - Stop MQTT consumer
    """
    # Startup
    logger.info("Starting Border Surveillance Command Center...")
    
    # Initialize database
    init_db()
    logger.info("Database initialized")
    
    # Start MQTT consumer
    consumer = get_mqtt_consumer()
    loop = asyncio.get_event_loop()
    consumer.start(loop)
    logger.info("MQTT consumer started")
    
    yield
    
    # Shutdown
    logger.info("Shutting down...")
    consumer.stop()


# Create FastAPI app
app = FastAPI(
    title=settings.APP_NAME,
    version=settings.VERSION,
    lifespan=lifespan,
)

# CORS configuration
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Include routers
app.include_router(alerts.router)
app.include_router(websocket.router)
app.include_router(video.router)


@app.get("/")
async def root():
    """Health check endpoint."""
    return {
        "service": settings.APP_NAME,
        "version": settings.VERSION,
        "status": "operational",
    }


@app.get("/health")
async def health():
    """Detailed health check."""
    consumer = get_mqtt_consumer()
    return {
        "status": "healthy",
        "mqtt_connected": consumer.client.is_connected(),
        "active_websockets": len(consumer.active_connections),
    }


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(
        "app.main:app",
        host=settings.HOST,
        port=settings.PORT,
        reload=settings.DEBUG,
    )
