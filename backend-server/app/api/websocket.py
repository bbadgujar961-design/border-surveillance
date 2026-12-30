"""
=============================================================================
WEBSOCKET ENDPOINT
File: app/api/websocket.py

Real-time alert broadcasting via WebSocket.
=============================================================================
"""

import asyncio
import logging
from fastapi import APIRouter, WebSocket, WebSocketDisconnect

from app.services.mqtt_consumer import get_mqtt_consumer

logger = logging.getLogger(__name__)

router = APIRouter(tags=["websocket"])


@router.websocket("/ws/alerts")
async def websocket_alerts(websocket: WebSocket):
    """
    WebSocket endpoint for real-time alert streaming.
    
    Protocol:
    - Client connects to ws://localhost:8000/ws/alerts
    - Server sends JSON messages: {"type": "alert", "data": {...}}
    - Server sends periodic heartbeats: {"type": "heartbeat"}
    - Client can send: {"type": "ping"} to keep connection alive
    """
    consumer = get_mqtt_consumer()
    
    await websocket.accept()
    await consumer.register_websocket(websocket)
    
    logger.info("WebSocket client connected")
    
    try:
        # Send initial connection confirmation
        await websocket.send_json({
            "type": "connected",
            "message": "Connected to alert stream",
        })
        
        # Keep connection alive and handle client messages
        while True:
            try:
                # Wait for client messages with timeout
                data = await asyncio.wait_for(websocket.receive_json(), timeout=30.0)
                
                # Handle client pings
                if data.get("type") == "ping":
                    await websocket.send_json({"type": "pong"})
                    
            except asyncio.TimeoutError:
                # Send heartbeat to keep connection alive
                try:
                    await websocket.send_json({"type": "heartbeat"})
                except:
                    break
                    
    except WebSocketDisconnect:
        logger.info("WebSocket client disconnected normally")
    except Exception as e:
        logger.error(f"WebSocket error: {e}")
    finally:
        await consumer.unregister_websocket(websocket)
