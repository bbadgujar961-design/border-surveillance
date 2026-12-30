"""
=============================================================================
 MAIN PIPELINE ORCHESTRATOR
 File: src/main.py

 This is the entry point for the Edge Node.  It wires together all three
 modules into a single real-time processing pipeline:

   RTSP Stream -> Pre-processing -> YOLOv8 Inference -> DeepSORT Tracking
     -> Tripwire/Zone Evaluation -> MQTT Alert Publication

 The pipeline runs in a single main loop with the following timing budget
 per frame at 15 FPS:

   Budget:  66 ms per frame (1000ms / 15 FPS)
   -----------------------------------------------
   RTSP read:         ~1 ms  (threaded, non-blocking)
   CLAHE enhance:     ~2 ms  (conditional, L-channel only)
   YOLO preprocess:   ~3 ms  (letterbox + normalise)
   YOLO inference:   ~40 ms  (INT8 on quad-core CPU)
   NMS postprocess:   ~2 ms  (vectorised NumPy)
   DeepSORT track:   ~10 ms  (Kalman + Hungarian + MobileNet embed)
   Threat evaluate:   ~1 ms  (geometry + MQTT publish)
   Draw overlays:     ~2 ms  (optional, for preview)
   -----------------------------------------------
   Total:           ~61 ms   (within 66 ms budget)

 Usage:
   python src/main.py
   python src/main.py --config config/edge_config.yaml
   python src/main.py --config config/edge_config.yaml --no-preview
=============================================================================
"""

import os
import sys
import cv2
import time
import signal
import argparse
import yaml
import numpy as np
from pathlib import Path
from loguru import logger

# -----------------------------------------------------------
# Resolve project root (so we can run from any directory).
# -----------------------------------------------------------
PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from src.modules.ingestion import RTSPIngestion
from src.modules.detector import InferenceEngine, Detection
from src.modules.threat import (
    ThreatEngine, Tripwire, RestrictedZone,
    MQTTPublisher,
)


def load_config(config_path: str) -> dict:
    """Load YAML configuration file."""
    path = Path(config_path)
    if not path.is_absolute():
        path = PROJECT_ROOT / path

    if not path.exists():
        logger.error(f"Config file not found: {path}")
        sys.exit(1)

    with open(path, 'r') as f:
        config = yaml.safe_load(f)

    logger.info(f"Configuration loaded from: {path}")
    return config


def setup_logging(config: dict) -> None:
    """Configure loguru logging from config."""
    output = config.get("output", {})
    log_level = output.get("log_level", "INFO")
    log_file = output.get("log_file", "logs/edge_node.log")

    # Remove default logger and add custom one.
    logger.remove()

    # Console output.
    logger.add(
        sys.stderr,
        level=log_level,
        format="<green>{time:HH:mm:ss}</green> | <level>{level: <8}</level> | {message}",
    )

    # File output (rotating, 10 MB per file, 5 files retained).
    log_path = PROJECT_ROOT / log_file
    log_path.parent.mkdir(parents=True, exist_ok=True)
    logger.add(
        str(log_path),
        level="DEBUG",
        rotation="10 MB",
        retention=5,
        format="{time:YYYY-MM-DD HH:mm:ss.SSS} | {level: <8} | {message}",
    )


def build_tripwires(config: dict) -> list:
    """Parse tripwire definitions from YAML config."""
    wires = []
    for w in config.get("tripwires", []):
        wires.append(Tripwire(
            name=w["name"],
            p1=tuple(w["p1"]),
            p2=tuple(w["p2"]),
        ))
    return wires


def build_zones(config: dict) -> list:
    """Parse restricted zone definitions from YAML config."""
    zones = []
    for z in config.get("zones", []):
        zones.append(RestrictedZone(
            name=z["name"],
            vertices=[tuple(v) for v in z["vertices"]],
        ))
    return zones


def draw_detection_overlays(
    frame: np.ndarray,
    detections: list,
    inference_ms: float,
    fps: float,
) -> np.ndarray:
    """
    Draw bounding boxes, track IDs, class labels, and performance
    telemetry on the frame for the preview window.
    """
    annotated = frame.copy()

    for det in detections:
        x1, y1, x2, y2 = det.bbox
        colour = (0, 255, 0) if det.class_label == "Human" else (255, 165, 0)

        # Bounding box.
        cv2.rectangle(annotated, (x1, y1), (x2, y2), colour, 2)

        # Label with track ID and confidence.
        label = f"{det.class_label}"
        if det.track_id is not None:
            label += f" #{det.track_id}"
        label += f" {det.confidence:.0%}"

        # Background rectangle for label readability.
        (tw, th), _ = cv2.getTextSize(label, cv2.FONT_HERSHEY_SIMPLEX, 0.5, 1)
        cv2.rectangle(annotated, (x1, y1 - th - 8), (x1 + tw + 4, y1), colour, -1)
        cv2.putText(annotated, label, (x1 + 2, y1 - 4),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.5, (0, 0, 0), 1, cv2.LINE_AA)

    # -----------------------------------------------------------
    # Performance HUD (top-left corner).
    # -----------------------------------------------------------
    hud_lines = [
        f"FPS: {fps:.1f}",
        f"Inference: {inference_ms:.1f} ms",
        f"Detections: {len(detections)}",
    ]

    for i, line in enumerate(hud_lines):
        y = 25 + i * 22
        cv2.putText(annotated, line, (10, y),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0, 255, 0), 2, cv2.LINE_AA)

    return annotated


class EdgePipeline:
    """
    Main edge node processing pipeline.
    Orchestrates: Ingestion -> Inference -> Tracking -> Threat -> MQTT.
    """

    def __init__(self, config: dict):
        self.config = config
        self._running = False

        # -------------------------------------------------------
        # Resolve model path.
        # -------------------------------------------------------
        inference_cfg = config.get("inference", {})
        model_path = inference_cfg.get("model_path", "models/yolov8n_openvino_int8/yolov8n.xml")
        if not Path(model_path).is_absolute():
            model_path = str(PROJECT_ROOT / model_path)

        # -------------------------------------------------------
        # Module 1: Ingestion & Pre-processing.
        # -------------------------------------------------------
        camera_cfg = config.get("camera", {})
        preproc_cfg = config.get("preprocessing", {})

        self.ingestion = RTSPIngestion(
            rtsp_url=camera_cfg.get("rtsp_url", "rtsp://localhost:8554/stream"),
            buffer_size=preproc_cfg.get("buffer_size", 150),
            clahe_clip=preproc_cfg.get("clahe_clip_limit", 3.0),
            clahe_tile=tuple(preproc_cfg.get("clahe_tile_size", [8, 8])),
            auto_enhance=preproc_cfg.get("auto_enhance", True),
            brightness_threshold=preproc_cfg.get("brightness_threshold", 80),
            target_fps=camera_cfg.get("target_fps", 10),
        )

        # -------------------------------------------------------
        # Module 2: Inference & Tracking.
        # -------------------------------------------------------
        tracking_cfg = config.get("tracking", {})

        self.engine = InferenceEngine(
            model_path=model_path,
            confidence_threshold=inference_cfg.get("confidence_threshold", 0.45),
            nms_threshold=inference_cfg.get("nms_threshold", 0.5),
            input_size=tuple(inference_cfg.get("input_size", [640, 640])),
            device=inference_cfg.get("device", "CPU"),
            tracker_max_age=tracking_cfg.get("max_age", 30),
            tracker_n_init=tracking_cfg.get("n_init", 3),
        )

        # -------------------------------------------------------
        # Module 3: Threat Logic & MQTT.
        # -------------------------------------------------------
        mqtt_cfg = config.get("mqtt", {})
        threat_cfg = config.get("threat", {})

        self.mqtt_publisher = MQTTPublisher(
            broker_host=mqtt_cfg.get("broker_host", "localhost"),
            broker_port=mqtt_cfg.get("broker_port", 1883),
            topic_prefix=mqtt_cfg.get("topic_prefix", "surveillance/alerts"),
            username=mqtt_cfg.get("username"),
            password=mqtt_cfg.get("password"),
            use_tls=mqtt_cfg.get("use_tls", False),
        )

        self.threat_engine = ThreatEngine(
            camera_id=camera_cfg.get("id", "CAM_01"),
            tripwires=build_tripwires(config),
            zones=build_zones(config),
            mqtt_publisher=self.mqtt_publisher,
            mqtt_topic=mqtt_cfg.get("topic_prefix", "surveillance/alerts"),
            cooldown_seconds=threat_cfg.get("cooldown_seconds", 10.0),
        )

        # Output settings.
        self.show_preview = config.get("output", {}).get("show_preview", True)

    def start(self) -> None:
        """Start the full edge pipeline."""
        logger.info("=" * 60)
        logger.info("  BORDER SURVEILLANCE EDGE NODE")
        logger.info("  Starting pipeline...")
        logger.info("=" * 60)

        # Connect MQTT.
        mqtt_ok = self.mqtt_publisher.connect()
        if mqtt_ok:
            logger.info("MQTT broker connected.")
        else:
            logger.warning(
                "MQTT broker not available. Alerts will be logged locally. "
                "Start Mosquitto: mosquitto -v"
            )

        # Start RTSP ingestion.
        stream_ok = self.ingestion.start()
        if not stream_ok:
            logger.error("Failed to open RTSP stream. Exiting.")
            return

        # Wait for first frame.
        logger.info("Waiting for first frame...")
        for _ in range(50):  # 5 seconds timeout.
            ret, _, _, _ = self.ingestion.read()
            if ret:
                break
            time.sleep(0.1)
        else:
            logger.error("No frames received within 5 seconds. Check RTSP URL.")
            self.ingestion.stop()
            return

        logger.info("First frame received. Pipeline running.")
        logger.info(f"Press 'q' to quit (if preview is enabled).")

        self._running = True
        self._main_loop()

    def _main_loop(self) -> None:
        """
        The core processing loop.

        Timing:
        We don't use cv2.waitKey() for frame pacing because it blocks
        the thread.  Instead, we run as fast as the inference allows
        (the RTSP ingestion thread handles frame pacing independently).
        """
        frame_count = 0
        fps_timer = time.monotonic()
        display_fps = 0.0

        while self._running:
            # ---------------------------------------------------
            # Pull the latest frame from the ingestion module.
            # ---------------------------------------------------
            ret, enhanced_frame, raw_frame, timestamp = self.ingestion.read()
            if not ret:
                time.sleep(0.01)
                continue

            # ---------------------------------------------------
            # Module 2: Inference + Tracking.
            # ---------------------------------------------------
            detections = self.engine.process_frame(enhanced_frame)

            # ---------------------------------------------------
            # Module 3: Threat evaluation + MQTT.
            # ---------------------------------------------------
            alerts = self.threat_engine.evaluate(detections, raw_frame)

            # Log alerts.
            for alert in alerts:
                logger.warning(
                    f"BREACH: {alert['class']} track #{alert['track_id']} | "
                    f"{alert['breach_type']}: {alert['breach_name']} | "
                    f"Score: {alert['threat_score']} | "
                    f"Payload: {alert['payload_size_kb']} KB"
                )

            # ---------------------------------------------------
            # FPS calculation.
            # ---------------------------------------------------
            frame_count += 1
            elapsed = time.monotonic() - fps_timer
            if elapsed >= 1.0:
                display_fps = frame_count / elapsed
                frame_count = 0
                fps_timer = time.monotonic()

                # Periodic telemetry log.
                logger.debug(
                    f"Pipeline: {display_fps:.1f} FPS | "
                    f"Inference: {self.engine.inference_time_ms:.1f} ms | "
                    f"Buffer: {self.ingestion.buffer.count} frames | "
                    f"MQTT alerts: {self.threat_engine.total_alerts}"
                )

            # ---------------------------------------------------
            # Preview window (optional, for debugging).
            # ---------------------------------------------------
            if self.show_preview:
                display = self.threat_engine.draw_overlays(enhanced_frame)
                display = draw_detection_overlays(
                    display, detections,
                    self.engine.inference_time_ms,
                    display_fps,
                )
                cv2.imshow("Edge Node - Border Surveillance", display)

                key = cv2.waitKey(1) & 0xFF
                if key == ord('q'):
                    logger.info("Quit signal received (key 'q').")
                    self._running = False
                elif key == ord('s'):
                    # Manual snapshot.
                    snap_path = PROJECT_ROOT / "output" / f"snapshot_{int(time.time())}.jpg"
                    cv2.imwrite(str(snap_path), raw_frame)
                    logger.info(f"Snapshot saved: {snap_path}")

    def stop(self) -> None:
        """Gracefully shut down all modules."""
        logger.info("Shutting down pipeline...")
        self._running = False
        self.ingestion.stop()
        self.mqtt_publisher.disconnect()
        cv2.destroyAllWindows()
        logger.info("Pipeline stopped.")


def main():
    parser = argparse.ArgumentParser(
        description="Border Surveillance Edge Node - AI Video Analytics Pipeline"
    )
    parser.add_argument(
        "--config", "-c",
        type=str,
        default="config/edge_config.yaml",
        help="Path to YAML configuration file (default: config/edge_config.yaml)"
    )
    parser.add_argument(
        "--no-preview",
        action="store_true",
        help="Disable the live preview window (for headless operation)"
    )
    args = parser.parse_args()

    # Load configuration.
    config = load_config(args.config)

    # Override preview setting from CLI.
    if args.no_preview:
        config.setdefault("output", {})["show_preview"] = False

    # Setup logging.
    setup_logging(config)

    # Build and start the pipeline.
    pipeline = EdgePipeline(config)

    # Handle SIGINT (Ctrl+C) gracefully.
    def signal_handler(sig, frame):
        logger.info("SIGINT received. Shutting down...")
        pipeline.stop()
        sys.exit(0)

    signal.signal(signal.SIGINT, signal_handler)

    try:
        pipeline.start()
    except KeyboardInterrupt:
        pass
    finally:
        pipeline.stop()


if __name__ == "__main__":
    main()
