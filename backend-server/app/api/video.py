"""
=============================================================================
VIDEO STREAMING ROUTER
File: app/api/video.py

WebSocket endpoint for live video streaming from edge nodes.
Supports multiple video sources including RTSP, file streams, and webcam feeds.
=============================================================================
"""

import asyncio
import logging
import cv2
import numpy as np
from fastapi import APIRouter, WebSocket, WebSocketDisconnect
from typing import Optional

logger = logging.getLogger(__name__)

# Create router
router = APIRouter(prefix="/video", tags=["video"])

class VideoStreamManager:
    """Manages video streaming connections and sources."""
    
    def __init__(self):
        self.active_connections: set[WebSocket] = set()
        self.stream_tasks: dict[WebSocket, asyncio.Task] = {}
        self.current_source: Optional[str] = None
        
    async def connect(self, websocket: WebSocket):
        """Accept new WebSocket connection."""
        await websocket.accept()
        self.active_connections.add(websocket)
        logger.info(f"New video connection. Total: {len(self.active_connections)}")
        
    def disconnect(self, websocket: WebSocket):
        """Remove disconnected WebSocket."""
        if websocket in self.active_connections:
            self.active_connections.remove(websocket)
            
        # Cancel streaming task
        if websocket in self.stream_tasks:
            self.stream_tasks[websocket].cancel()
            del self.stream_tasks[websocket]
            
        logger.info(f"Video connection closed. Total: {len(self.active_connections)}")
    
    async def stream_test_video(self, websocket: WebSocket):
        """Stream test video file for demonstration."""
        video_path = "test_footage.mp4"
        
        try:
            cap = cv2.VideoCapture(video_path)
            if not cap.isOpened():
                logger.error(f"Cannot open video file: {video_path}")
                await websocket.send_text("ERROR:Cannot open video file")
                return
            
            while True:
                ret, frame = cap.read()
                if not ret:
                    # Loop video
                    cap.set(cv2.CAP_PROP_POS_FRAMES, 0)
                    continue
                
                # Resize for streaming
                frame = cv2.resize(frame, (854, 480))
                
                # Encode as JPEG
                _, buffer = cv2.imencode('.jpg', frame, [
                    cv2.IMWRITE_JPEG_QUALITY, 80,
                    cv2.IMWRITE_JPEG_PROGRESSIVE, 1
                ])
                
                await websocket.send_bytes(buffer.tobytes())
                await asyncio.sleep(0.033)  # ~30 FPS
                
        except asyncio.CancelledError:
            logger.info("Test video streaming cancelled")
        except Exception as e:
            logger.error(f"Test video streaming error: {e}")
            await websocket.send_text(f"ERROR:{str(e)}")
        finally:
            if 'cap' in locals():
                cap.release()
    
    async def stream_edge_video(self, websocket: WebSocket):
        """Stream video from edge node (simulated for demo)."""
        # In production, this would connect to edge node's RTSP/WebRTC stream
        # For demo, we'll use a static message
        try:
            while True:
                await websocket.send_text("INFO:Edge node stream not available in demo mode")
                await asyncio.sleep(5)
        except asyncio.CancelledError:
            logger.info("Edge video streaming cancelled")
        except Exception as e:
            logger.error(f"Edge video streaming error: {e}")

video_manager = VideoStreamManager()

@router.websocket("/feed")
async def video_feed_endpoint(websocket: WebSocket, source: str = "test"):
    """
    WebSocket endpoint for live video streaming.
    
    Parameters:
    - source: "test" for test video, "edge" for edge node stream
    """
    await video_manager.connect(websocket)
    
    try:
        # Receive client requests
        while True:
            data = await websocket.receive_text()
            
            if data.startswith("SOURCE:"):
                requested_source = data.split(":")[1]
                logger.info(f"Client requested source: {requested_source}")
                
                # Cancel existing stream task
                if websocket in video_manager.stream_tasks:
                    video_manager.stream_tasks[websocket].cancel()
                
                # Start new stream based on source
                if requested_source == "test":
                    task = asyncio.create_task(
                        video_manager.stream_test_video(websocket)
                    )
                elif requested_source == "edge":
                    task = asyncio.create_task(
                        video_manager.stream_edge_video(websocket)
                    )
                else:
                    await websocket.send_text("ERROR:Invalid source")
                    continue
                
                video_manager.stream_tasks[websocket] = task
                video_manager.current_source = requested_source
                
            elif data == "STATUS":
                status = {
                    "source": video_manager.current_source,
                    "connections": len(video_manager.active_connections)
                }
                await websocket.send_json(status)
                
    except WebSocketDisconnect:
        video_manager.disconnect(websocket)
    except Exception as e:
        logger.error(f"Video endpoint error: {e}")
        video_manager.disconnect(websocket)

@router.get("/sources")
async def get_available_sources():
    """Return available video sources."""
    return {
        "sources": [
            {"id": "test", "name": "Test Footage", "description": "Sample surveillance video"},
            {"id": "edge", "name": "Edge Node Stream", "description": "Live feed from border cameras"},
        ]
    }

@router.get("/status")
async def get_streaming_status():
    """Get current streaming statistics."""
    return {
        "active_connections": len(video_manager.active_connections),
        "current_source": video_manager.current_source,
        "stream_tasks": len(video_manager.stream_tasks),
    }