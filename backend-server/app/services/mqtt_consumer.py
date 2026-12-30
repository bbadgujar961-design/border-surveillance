"""
=============================================================================
MODULE 1: MQTT CONSUMER + WEBSOCKET BROADCASTER
File: app/services/mqtt_consumer.py

Background MQTT consumer that:
1. Subscribes to surveillance/alerts/# topic
2. Receives edge node alerts
3. Computes threat scores
4. Persists to database
5. Broadcasts to all connected WebSocket clients
=============================================================================
"""

import json
import asyncio
import logging
from datetime import datetime
from typing import Set
from fastapi import WebSocket

import paho.mqtt.client as mqtt
from sqlalchemy.orm import Session

from app.core.database import SessionLocal
from app.models.alert import Alert, Camera
from app.schemas.alert import AlertCreate
from app.services.threat_scoring import ThreatScoringEngine

logger = logging.getLogger(__name__)


class MQTTAlertConsumer:
    """
    MQTT consumer that listens for edge node alerts and broadcasts them
    via WebSocket to all connected dashboard clients.
    """

    def __init__(
        self,
        broker_host: str,
        broker_port: int,
        topic: str,
        username: str = None,
        password: str = None,
    ):
        self.broker_host = broker_host
        self.broker_port = broker_port
        self.topic = topic
        self.username = username
        self.password = password

        # WebSocket client registry
        self.active_connections: Set[WebSocket] = set()

        # MQTT client
        self.client = mqtt.Client(
            callback_api_version=mqtt.CallbackAPIVersion.VERSION2,
            client_id="command-center-backend",
        )
        self.client.on_connect = self._on_connect
        self.client.on_message = self._on_message
        self.client.on_disconnect = self._on_disconnect

        if username and password:
            self.client.username_pw_set(username, password)

        self._running = False
        self._loop = None

    def _on_connect(self, client, userdata, flags, rc, properties=None):
        """MQTT connection callback."""
        if rc == 0:
            logger.info(f"Connected to MQTT broker at {self.broker_host}:{self.broker_port}")
            client.subscribe(self.topic)
            logger.info(f"Subscribed to topic: {self.topic}")
        else:
            logger.error(f"MQTT connection failed with code {rc}")

    def _on_disconnect(self, client, userdata, flags, rc, properties=None):
        """MQTT disconnection callback."""
        if rc != 0:
            logger.warning(f"Unexpected MQTT disconnect: {rc}")

    def _on_message(self, client, userdata, msg):
        """
        MQTT message callback.
        
        This is called from the MQTT network loop thread, so we schedule
        the async processing on the FastAPI event loop.
        """
        try:
            payload = json.loads(msg.payload.decode("utf-8"))
            logger.info(f"Received alert from topic {msg.topic}: {payload.get('alert_id')}")

            # Schedule async processing
            if self._loop:
                asyncio.run_coroutine_threadsafe(
                    self._process_alert(payload),
                    self._loop
                )
        except json.JSONDecodeError as e:
            logger.error(f"Failed to decode MQTT message: {e}")
        except Exception as e:
            logger.error(f"Error processing MQTT message: {e}", exc_info=True)

    async def _process_alert(self, payload: dict):
        """
        Process incoming alert:
        1. Compute threat score
        2. Save to database
        3. Broadcast to WebSocket clients
        """
        db = SessionLocal()
        try:
            # ----------------------------------------------------------------
            # Extract and validate alert data
            # ----------------------------------------------------------------
            alert_id = payload.get("alert_id")
            camera_id = payload.get("camera_id")
            detected_class = payload.get("detected_class")
            posture = payload.get("posture", "Unknown")
            timestamp_str = payload.get("timestamp")

            # Parse timestamp
            timestamp = datetime.fromisoformat(timestamp_str.replace("Z", "+00:00"))

            # ----------------------------------------------------------------
            # Compute threat score using advanced scoring engine
            # ----------------------------------------------------------------
            threat_score, breakdown, threat_level = ThreatScoringEngine.compute_threat_score(
                detected_class=detected_class,
                posture=posture,
                trajectory="Unknown",  # TODO: Compute from track history
                timestamp=timestamp,
            )

            logger.info(
                f"Alert {alert_id}: {threat_level} ({threat_score}) - "
                f"Class: {detected_class}, Posture: {posture}"
            )

            # ----------------------------------------------------------------
            # Check for duplicate alert (idempotency)
            # ----------------------------------------------------------------
            existing = db.query(Alert).filter(Alert.alert_id == alert_id).first()
            if existing:
                logger.warning(f"Duplicate alert {alert_id}, skipping.")
                return

            # ----------------------------------------------------------------
            # Create Alert record
            # ----------------------------------------------------------------
            alert = Alert(
                alert_id=alert_id,
                camera_id=camera_id,
                timestamp=timestamp,
                detected_class=detected_class,
                posture=posture,
                track_id=payload.get("track_id"),
                confidence=payload.get("confidence", 0.0),
                bounding_box=payload.get("bounding_box", []),
                threat_score=threat_score,
                threat_level=threat_level,
                score_class=breakdown["class"],
                score_posture=breakdown["posture"],
                score_trajectory=breakdown["trajectory"],
                score_time=breakdown["time"],
                crop_image_base64=payload.get("crop_image_base64"),
            )

            db.add(alert)
            db.commit()
            db.refresh(alert)

            logger.info(f"Alert {alert_id} saved to database (ID: {alert.id})")

            # ----------------------------------------------------------------
            # Update camera last_seen timestamp
            # ----------------------------------------------------------------
            camera = db.query(Camera).filter(Camera.camera_id == camera_id).first()
            if camera:
                camera.last_seen = datetime.utcnow()
                db.commit()

            # ----------------------------------------------------------------
            # Broadcast to all WebSocket clients
            # ----------------------------------------------------------------
            await self._broadcast_alert(alert.to_dict())

        except Exception as e:
            logger.error(f"Error processing alert: {e}", exc_info=True)
            db.rollback()
        finally:
            db.close()

    async def _broadcast_alert(self, alert_data: dict):
        """
        Broadcast alert to all connected WebSocket clients.
        
        Disconnected clients are removed from the registry.
        """
        disconnected = set()
        
        for websocket in self.active_connections:
            try:
                await websocket.send_json({
                    "type": "alert",
                    "data": alert_data,
                })
            except Exception as e:
                logger.warning(f"Failed to send to WebSocket client: {e}")
                disconnected.add(websocket)

        # Remove disconnected clients
        self.active_connections -= disconnected

    def start(self, loop: asyncio.AbstractEventLoop):
        """
        Start the MQTT consumer in a background thread.
        
        Args:
            loop: The FastAPI event loop for scheduling async tasks.
        """
        self._loop = loop
        self._running = True

        # Connect to MQTT broker
        self.client.connect(self.broker_host, self.broker_port, keepalive=60)

        # Start MQTT network loop in background thread
        self.client.loop_start()

        logger.info("MQTT consumer started.")

    def stop(self):
        """Stop the MQTT consumer."""
        self._running = False
        self.client.loop_stop()
        self.client.disconnect()
        logger.info("MQTT consumer stopped.")

    async def register_websocket(self, websocket: WebSocket):
        """Register a new WebSocket client."""
        self.active_connections.add(websocket)
        logger.info(f"WebSocket client connected. Total: {len(self.active_connections)}")

    async def unregister_websocket(self, websocket: WebSocket):
        """Unregister a WebSocket client."""
        self.active_connections.discard(websocket)
        logger.info(f"WebSocket client disconnected. Total: {len(self.active_connections)}")


# Global singleton
mqtt_consumer = None


def get_mqtt_consumer() -> MQTTAlertConsumer:
    """Get the global MQTT consumer instance."""
    global mqtt_consumer
    if mqtt_consumer is None:
        from app.core.config import settings
        mqtt_consumer = MQTTAlertConsumer(
            broker_host=settings.MQTT_BROKER_HOST,
            broker_port=settings.MQTT_BROKER_PORT,
            topic=settings.MQTT_TOPIC,
            username=settings.MQTT_USERNAME,
            password=settings.MQTT_PASSWORD,
        )
    return mqtt_consumer
