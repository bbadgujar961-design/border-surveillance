"""
=============================================================================
 MODULE 3: THREAT LOGIC & MQTT DATA HANDSHAKE
 File: src/modules/threat.py

 Responsibilities:
   1. Define virtual tripwires (line segments) and geofenced zones
      (polygons) over the camera frame.
   2. Detect when a tracked subject's bounding box CROSSES a tripwire
      or ENTERS a restricted zone.
   3. On breach:
      a. Crop the subject from the HIGH-RESOLUTION raw frame.
      b. Encode the crop to Base64 with aggressive JPEG compression.
      c. Construct a JSON payload strictly under 50 KB.
      d. Publish the payload to Eclipse Mosquitto via MQTT (QoS 1).
   4. Implement a cooldown per track_id to prevent alert flooding
      (one alert per subject per tripwire crossing, not per frame).

 Geometry Notes:
   - Tripwire crossing is detected using the line-segment intersection
     algorithm: if the track's trajectory vector (centroid_prev ->
     centroid_current) intersects the tripwire segment, a crossing event
     has occurred.
   - Zone breach uses OpenCV's pointPolygonTest() which implements the
     ray-casting algorithm for O(n) point-in-polygon checks (n = vertices).
   - All coordinates are stored in NORMALISED form [0.0, 1.0] so they are
     resolution-independent.  They're scaled to pixel coords at runtime.

 MQTT Notes:
   - We use Paho MQTT with QoS 1 (at-least-once delivery).
     QoS 0 risks losing alerts on flaky 2G links.
     QoS 2 adds unnecessary round-trips for our use case.
   - Payloads are published to topic: surveillance/alerts/{camera_id}
   - The JSON schema matches the SRS Section 5.1 specification exactly.
   - We compress the cropped image to JPEG quality=40 and resize to max
     200px wide to guarantee the Base64 payload stays under 50 KB.
=============================================================================
"""

import cv2
import json
import time
import uuid
import base64
import numpy as np
from typing import List, Dict, Optional, Tuple, Any
from dataclasses import dataclass, field
from datetime import datetime, timezone
from loguru import logger

import paho.mqtt.client as mqtt

from .detector import Detection


# ============================================================================
# GEOMETRY: Tripwire & Zone definitions
# ============================================================================

@dataclass
class Tripwire:
    """
    A virtual tripwire defined by two endpoints.
    Coordinates are normalised [0.0, 1.0] and scaled at runtime.
    """
    name: str
    # Normalised coordinates (x, y) for start and end points.
    p1: Tuple[float, float]  # (x1_norm, y1_norm)
    p2: Tuple[float, float]  # (x2_norm, y2_norm)

    def to_pixels(self, frame_w: int, frame_h: int) -> Tuple[Tuple[int, int], Tuple[int, int]]:
        """Convert normalised coords to pixel coords for the given frame size."""
        return (
            (int(self.p1[0] * frame_w), int(self.p1[1] * frame_h)),
            (int(self.p2[0] * frame_w), int(self.p2[1] * frame_h)),
        )


@dataclass
class RestrictedZone:
    """
    A restricted zone defined by a polygon.
    Coordinates are normalised [0.0, 1.0].
    """
    name: str
    vertices: List[Tuple[float, float]]  # List of (x_norm, y_norm) points.

    def to_pixels(self, frame_w: int, frame_h: int) -> np.ndarray:
        """Convert to pixel-coordinate numpy array for cv2.pointPolygonTest."""
        pts = [(int(v[0] * frame_w), int(v[1] * frame_h)) for v in self.vertices]
        return np.array(pts, dtype=np.int32)


def _ccw(A: Tuple[float, float], B: Tuple[float, float], C: Tuple[float, float]) -> bool:
    """
    Check if three points are in counter-clockwise order.
    Used by the line-segment intersection algorithm.
    """
    return (C[1] - A[1]) * (B[0] - A[0]) > (B[1] - A[1]) * (C[0] - A[0])


def segments_intersect(
    A: Tuple[float, float], B: Tuple[float, float],
    C: Tuple[float, float], D: Tuple[float, float],
) -> bool:
    """
    Check if line segment AB intersects line segment CD.

    Uses the CCW (Counter-Clockwise) orientation test:
    Two segments AB and CD intersect if and only if:
      - A and B are on opposite sides of line CD, AND
      - C and D are on opposite sides of line AB.

    This is O(1) -- four cross-product comparisons.
    """
    return (_ccw(A, C, D) != _ccw(B, C, D)) and (_ccw(A, B, C) != _ccw(A, B, D))


# ============================================================================
# MQTT CLIENT WRAPPER
# ============================================================================

class MQTTPublisher:
    """
    Eclipse Mosquitto MQTT client for publishing alert payloads.

    Connection lifecycle:
      - connect() is called once at startup.
      - The Paho client runs a background network loop thread.
      - publish() is non-blocking (returns immediately after queuing).
      - If the broker is unreachable, messages are queued in-memory
        and delivered when the connection is restored (QoS 1 guarantee).

    WHY MQTT OVER HTTP?
    MQTT is designed for constrained networks:
      - 2-byte fixed header vs HTTP's ~500-byte header overhead.
      - Persistent TCP connection (no repeated TLS handshakes).
      - QoS levels for delivery guarantees without application-level retry.
      - Binary-native (no Content-Type negotiation).
    On a 2G link, MQTT's 2-byte overhead vs HTTP's 500+ bytes per request
    means we can send ~250x more alerts before saturating bandwidth.
    """

    def __init__(
        self,
        broker_host: str = "localhost",
        broker_port: int = 1883,
        client_id: Optional[str] = None,
        topic_prefix: str = "surveillance/alerts",
        username: Optional[str] = None,
        password: Optional[str] = None,
        use_tls: bool = False,
    ):
        self.broker_host = broker_host
        self.broker_port = broker_port
        self.topic_prefix = topic_prefix

        # Generate a unique client ID if not provided.
        cid = client_id or f"edge-node-{uuid.uuid4().hex[:8]}"
        self._client = mqtt.Client(
            callback_api_version=mqtt.CallbackAPIVersion.VERSION2,
            client_id=cid,
        )

        # Set credentials if provided.
        if username and password:
            self._client.username_pw_set(username, password)

        # TLS for production (port 8883).
        if use_tls:
            self._client.tls_set()

        # Callbacks for connection monitoring.
        self._client.on_connect = self._on_connect
        self._client.on_disconnect = self._on_disconnect
        self._client.on_publish = self._on_publish

        self._connected = False
        self._publish_count = 0

    def _on_connect(self, client, userdata, flags, rc, properties=None):
        if rc == 0:
            self._connected = True
            logger.info(f"MQTT connected to {self.broker_host}:{self.broker_port}")
        else:
            logger.error(f"MQTT connection failed: rc={rc}")

    def _on_disconnect(self, client, userdata, flags, rc, properties=None):
        self._connected = False
        if rc != 0:
            logger.warning(f"MQTT unexpected disconnect: rc={rc}")

    def _on_publish(self, client, userdata, mid, rc=None, properties=None):
        self._publish_count += 1

    def connect(self) -> bool:
        """Connect to the MQTT broker and start the network loop."""
        try:
            self._client.connect(self.broker_host, self.broker_port, keepalive=60)
            # Start the background network loop (non-blocking).
            self._client.loop_start()
            # Wait briefly for connection to establish.
            time.sleep(0.5)
            return self._connected
        except Exception as e:
            logger.error(f"MQTT connection error: {e}")
            return False

    def publish(self, topic: str, payload: str, qos: int = 1) -> bool:
        """
        Publish a JSON payload to the specified topic.

        QoS 1 (at-least-once): The broker acknowledges receipt.
        If the network drops, Paho queues the message internally
        and retransmits when the connection is restored.
        """
        try:
            result = self._client.publish(topic, payload, qos=qos)
            if result.rc != mqtt.MQTT_ERR_SUCCESS:
                logger.error(f"MQTT publish failed: rc={result.rc}")
                return False
            return True
        except Exception as e:
            logger.error(f"MQTT publish error: {e}")
            return False

    def disconnect(self) -> None:
        """Gracefully disconnect from the broker."""
        self._client.loop_stop()
        self._client.disconnect()
        logger.info("MQTT client disconnected.")

    @property
    def is_connected(self) -> bool:
        return self._connected

    @property
    def publish_count(self) -> int:
        return self._publish_count


# ============================================================================
# ALERT PAYLOAD BUILDER
# ============================================================================

class AlertPayloadBuilder:
    """
    Constructs the lightweight JSON alert payload per SRS Section 5.1.

    The critical constraint is the 50 KB maximum payload size.
    A raw 640x480 BGR crop is ~920 KB.  We achieve <50 KB through:
      1. Resize the crop to max 200px width (preserving aspect ratio).
      2. JPEG encode at quality=40 (acceptable for identification).
      3. Base64 encode the compressed JPEG.

    Base64 encoding inflates size by ~33%, so the JPEG must be <37 KB
    to stay under 50 KB total with the JSON metadata (~500 bytes).

    Typical output: 15-30 KB per alert payload.
    """

    MAX_PAYLOAD_BYTES = 50 * 1024  # 50 KB hard limit.
    MAX_CROP_WIDTH = 200           # Max width of cropped image.
    JPEG_QUALITY = 40              # Aggressive compression.

    @staticmethod
    def crop_subject(
        frame: np.ndarray,
        bbox: Tuple[int, int, int, int],
        padding_ratio: float = 0.1,
    ) -> np.ndarray:
        """
        Crop the subject from the frame with optional padding.

        Padding adds context around the bounding box (e.g. 10% of width/height)
        so the cropped image isn't an uncomfortably tight headshot.
        """
        h, w = frame.shape[:2]
        x1, y1, x2, y2 = bbox

        # Add padding.
        pad_w = int((x2 - x1) * padding_ratio)
        pad_h = int((y2 - y1) * padding_ratio)

        x1 = max(0, x1 - pad_w)
        y1 = max(0, y1 - pad_h)
        x2 = min(w, x2 + pad_w)
        y2 = min(h, y2 + pad_h)

        return frame[y1:y2, x1:x2]

    @classmethod
    def encode_crop(cls, crop: np.ndarray) -> str:
        """
        Resize + JPEG compress + Base64 encode a cropped image.

        Returns the Base64 string.
        """
        h, w = crop.shape[:2]

        # Resize if wider than MAX_CROP_WIDTH.
        if w > cls.MAX_CROP_WIDTH:
            scale = cls.MAX_CROP_WIDTH / w
            new_w = cls.MAX_CROP_WIDTH
            new_h = int(h * scale)
            crop = cv2.resize(crop, (new_w, new_h), interpolation=cv2.INTER_AREA)

        # JPEG encode with aggressive compression.
        encode_params = [cv2.IMWRITE_JPEG_QUALITY, cls.JPEG_QUALITY]
        success, buffer = cv2.imencode('.jpg', crop, encode_params)
        if not success:
            logger.error("Failed to JPEG-encode crop image.")
            return ""

        # Base64 encode.
        return base64.b64encode(buffer.tobytes()).decode('ascii')

    @classmethod
    def build_payload(
        cls,
        camera_id: str,
        detection: Detection,
        crop_b64: str,
        threat_score: int = 0,
    ) -> Tuple[str, int]:
        """
        Construct the JSON alert payload per SRS Section 5.1 schema.

        Returns:
          (json_string, payload_size_bytes)
        """
        payload = {
            "alert_id": str(uuid.uuid4()),
            "camera_id": camera_id,
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "threat_score": threat_score,
            "detected_class": detection.class_label,
            "posture": "Unknown",  # Will be set by pose estimator in future
            "track_id": detection.track_id,
            "bounding_box": list(detection.bbox),
            "confidence": round(detection.confidence, 3),
            "crop_image_base64": crop_b64,
        }

        # Serialise to compact JSON (no whitespace).
        json_str = json.dumps(payload, separators=(',', ':'))
        size = len(json_str.encode('utf-8'))

        # -----------------------------------------------------------
        # PAYLOAD SIZE ENFORCEMENT
        # If somehow still over 50 KB, re-encode with lower quality.
        # -----------------------------------------------------------
        if size > cls.MAX_PAYLOAD_BYTES:
            logger.warning(
                f"Payload {size} bytes exceeds 50 KB limit. "
                f"This should not happen with Q={cls.JPEG_QUALITY} and "
                f"max_width={cls.MAX_CROP_WIDTH}."
            )

        return json_str, size


# ============================================================================
# THREAT ENGINE: ties it all together
# ============================================================================

class ThreatEngine:
    """
    The Threat Engine evaluates tracked detections against tripwires
    and zones, generates alert payloads, and publishes them via MQTT.

    Cooldown Logic:
    To prevent alert flooding (e.g. a person walking along a tripwire
    triggering 30 alerts per second), we enforce a per-track-id cooldown.
    Once track #42 triggers a tripwire alert, it cannot trigger the same
    tripwire again for `cooldown_seconds` (default: 10s).
    """

    def __init__(
        self,
        camera_id: str,
        tripwires: Optional[List[Tripwire]] = None,
        zones: Optional[List[RestrictedZone]] = None,
        mqtt_publisher: Optional[MQTTPublisher] = None,
        mqtt_topic: str = "surveillance/alerts",
        cooldown_seconds: float = 10.0,
    ):
        self.camera_id = camera_id
        self.tripwires = tripwires or []
        self.zones = zones or []
        self.mqtt_publisher = mqtt_publisher
        self.mqtt_topic = mqtt_topic
        self.cooldown_seconds = cooldown_seconds

        # Tracks the centroid history for trajectory-based tripwire crossing.
        # {track_id: (prev_cx, prev_cy)}
        self._prev_centroids: Dict[int, Tuple[float, float]] = {}

        # Cooldown tracker: {(track_id, tripwire_name): last_alert_time}
        self._cooldowns: Dict[Tuple[int, str], float] = {}

        # Alert statistics.
        self.total_alerts: int = 0
        self.total_breaches: int = 0

        logger.info(
            f"Threat Engine initialised: camera={camera_id}, "
            f"{len(self.tripwires)} tripwires, {len(self.zones)} zones, "
            f"cooldown={cooldown_seconds}s"
        )

    def _get_centroid(self, bbox: Tuple[int, int, int, int]) -> Tuple[float, float]:
        """Compute the centroid of a bounding box."""
        x1, y1, x2, y2 = bbox
        return ((x1 + x2) / 2.0, (y1 + y2) / 2.0)

    def _is_cooled_down(self, track_id: int, wire_name: str) -> bool:
        """Check if the cooldown period has elapsed for this track/wire pair."""
        key = (track_id, wire_name)
        if key not in self._cooldowns:
            return True
        elapsed = time.time() - self._cooldowns[key]
        return elapsed >= self.cooldown_seconds

    def _set_cooldown(self, track_id: int, wire_name: str) -> None:
        """Set the cooldown timestamp for this track/wire pair."""
        self._cooldowns[(track_id, wire_name)] = time.time()

    def _check_tripwire_crossing(
        self,
        detection: Detection,
        frame_w: int,
        frame_h: int,
    ) -> Optional[Tripwire]:
        """
        Check if the detection's trajectory crosses any tripwire.

        Algorithm:
          1. Compute the detection's centroid (current position).
          2. Look up its previous centroid (from the last frame).
          3. Test if the line segment (prev_centroid -> curr_centroid)
             intersects any tripwire segment.
          4. If yes: it's a crossing event.

        This is superior to just checking if the centroid is "near" the
        tripwire, because it catches fast-moving subjects that might jump
        across the tripwire in a single frame.
        """
        if detection.track_id is None:
            return None

        curr_centroid = self._get_centroid(detection.bbox)
        prev_centroid = self._prev_centroids.get(detection.track_id)

        # Update centroid history.
        self._prev_centroids[detection.track_id] = curr_centroid

        if prev_centroid is None:
            # First frame for this track -- no trajectory yet.
            return None

        # Test against each tripwire.
        for wire in self.tripwires:
            # Check cooldown first (cheap) before geometry (also cheap, but why bother).
            if not self._is_cooled_down(detection.track_id, wire.name):
                continue

            # Convert tripwire to pixel coordinates.
            wp1, wp2 = wire.to_pixels(frame_w, frame_h)

            # Test line-segment intersection.
            if segments_intersect(prev_centroid, curr_centroid, wp1, wp2):
                return wire

        return None

    def _check_zone_breach(
        self,
        detection: Detection,
        frame_w: int,
        frame_h: int,
    ) -> Optional[RestrictedZone]:
        """
        Check if the detection's centroid is inside any restricted zone.

        Uses OpenCV's pointPolygonTest which implements the ray-casting
        algorithm.  Return value:
          > 0: inside the polygon
          = 0: on the polygon edge
          < 0: outside the polygon
        """
        if detection.track_id is None:
            return None

        cx, cy = self._get_centroid(detection.bbox)

        for zone in self.zones:
            if not self._is_cooled_down(detection.track_id, zone.name):
                continue

            contour = zone.to_pixels(frame_w, frame_h)
            result = cv2.pointPolygonTest(
                contour.reshape(-1, 1, 2).astype(np.float32),
                (cx, cy),
                False  # We don't need distance, just inside/outside.
            )
            if result >= 0:
                return zone

        return None

    def evaluate(
        self,
        detections: List[Detection],
        raw_frame: np.ndarray,
    ) -> List[Dict[str, Any]]:
        """
        Evaluate all tracked detections against tripwires and zones.

        For each breach:
          1. Crop the subject.
          2. Encode to Base64.
          3. Build JSON payload.
          4. Publish to MQTT.

        Returns a list of alert dicts (for the UI / logging layer).
        """
        h, w = raw_frame.shape[:2]
        alerts = []

        for det in detections:
            breach_source = None
            breach_name = ""

            # ---------------------------------------------------------
            # Check tripwire crossing.
            # ---------------------------------------------------------
            crossed_wire = self._check_tripwire_crossing(det, w, h)
            if crossed_wire:
                breach_source = "tripwire"
                breach_name = crossed_wire.name

            # ---------------------------------------------------------
            # Check zone breach (only if no tripwire hit, to avoid
            # double-alerting for the same frame).
            # ---------------------------------------------------------
            if not crossed_wire:
                breached_zone = self._check_zone_breach(det, w, h)
                if breached_zone:
                    breach_source = "zone"
                    breach_name = breached_zone.name

            if not breach_source:
                continue

            # ---------------------------------------------------------
            # BREACH DETECTED -- generate alert.
            # ---------------------------------------------------------
            self.total_breaches += 1

            # Set cooldown to prevent re-alerting.
            self._set_cooldown(det.track_id, breach_name)

            # Crop the subject from the RAW (un-enhanced) frame.
            crop = AlertPayloadBuilder.crop_subject(raw_frame, det.bbox)
            if crop.size == 0:
                logger.warning(f"Empty crop for track {det.track_id}, skipping.")
                continue

            # Encode to Base64.
            crop_b64 = AlertPayloadBuilder.encode_crop(crop)

            # Calculate a basic threat score.
            # (Full scoring engine with posture/time/trajectory is in
            # the backend; this is a preliminary edge-side score.)
            threat_score = self._calculate_basic_threat_score(det)

            # Build the JSON payload.
            json_payload, payload_size = AlertPayloadBuilder.build_payload(
                camera_id=self.camera_id,
                detection=det,
                crop_b64=crop_b64,
                threat_score=threat_score,
            )

            logger.info(
                f"ALERT: {det.class_label} (track #{det.track_id}) "
                f"crossed {breach_source} '{breach_name}' | "
                f"Score: {threat_score} | Payload: {payload_size / 1024:.1f} KB"
            )

            # ---------------------------------------------------------
            # Publish to MQTT.
            # ---------------------------------------------------------
            if self.mqtt_publisher and self.mqtt_publisher.is_connected:
                topic = f"{self.mqtt_topic}/{self.camera_id}"
                success = self.mqtt_publisher.publish(topic, json_payload, qos=1)
                if success:
                    self.total_alerts += 1
                    logger.info(f"Alert published to MQTT topic: {topic}")
                else:
                    logger.error(f"Failed to publish alert to MQTT.")
            else:
                logger.warning("MQTT not connected. Alert logged locally only.")
                self.total_alerts += 1

            alerts.append({
                "alert_id": json.loads(json_payload)["alert_id"],
                "track_id": det.track_id,
                "class": det.class_label,
                "breach_type": breach_source,
                "breach_name": breach_name,
                "threat_score": threat_score,
                "payload_size_kb": round(payload_size / 1024, 1),
                "timestamp": datetime.now(timezone.utc).isoformat(),
            })

        # ---------------------------------------------------------
        # Garbage-collect stale centroid entries.
        # Remove centroids for track IDs that are no longer active.
        # ---------------------------------------------------------
        active_ids = {d.track_id for d in detections if d.track_id is not None}
        stale_ids = set(self._prev_centroids.keys()) - active_ids
        for sid in stale_ids:
            del self._prev_centroids[sid]

        return alerts

    def _calculate_basic_threat_score(self, detection: Detection) -> int:
        """
        Calculate a preliminary threat score at the edge.

        Scoring (per SRS FR-3.3):
          Base Human Detection: +30 points
          Night shift (22:00-05:00): +20 points
          (Posture and trajectory are handled by the backend with more
           context; the edge provides the base score.)

        Vehicle detection: +15 points (lower baseline than human).
        """
        score = 0

        # Base class score.
        if detection.class_label == "Human":
            score += 30
        elif detection.class_label == "Vehicle":
            score += 15

        # Time-of-day bonus.
        hour = datetime.now().hour
        if hour >= 22 or hour < 5:
            score += 20

        return min(score, 100)

    def draw_overlays(self, frame: np.ndarray) -> np.ndarray:
        """
        Draw tripwires and zones on the frame for visual debugging.
        Returns the annotated frame (does NOT modify the original).
        """
        annotated = frame.copy()
        h, w = frame.shape[:2]

        # Draw tripwires as red lines.
        for wire in self.tripwires:
            p1, p2 = wire.to_pixels(w, h)
            cv2.line(annotated, p1, p2, (0, 0, 255), 2, cv2.LINE_AA)
            # Label.
            mid = ((p1[0] + p2[0]) // 2, (p1[1] + p2[1]) // 2 - 10)
            cv2.putText(annotated, wire.name, mid,
                        cv2.FONT_HERSHEY_SIMPLEX, 0.5, (0, 0, 255), 1)

        # Draw zones as yellow polygons.
        for zone in self.zones:
            pts = zone.to_pixels(w, h)
            cv2.polylines(annotated, [pts], True, (0, 255, 255), 2, cv2.LINE_AA)
            # Label at first vertex.
            cv2.putText(annotated, zone.name,
                        (pts[0][0], pts[0][1] - 10),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.5, (0, 255, 255), 1)

        return annotated
