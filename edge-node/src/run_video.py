"""
=============================================================================
RUN EDGE NODE WITH LOCAL VIDEO FILE (NO RTSP / NO FFMPEG NEEDED)
File: edge-node/src/run_video.py

This script lets you test the COMPLETE pipeline using any MP4/AVI video file
directly from disk, bypassing the RTSP simulator entirely.

Usage:
    python src/run_video.py --video test_footage/test_video.mp4
    python src/run_video.py --video test_footage/test_video.mp4 --no-preview
    python src/run_video.py --webcam

What it does:
    1. Opens a video file (or webcam) with OpenCV
    2. Applies CLAHE pre-processing (low-light enhancement)
    3. Runs YOLOv8 INT8 inference via OpenVINO
    4. Tracks objects with DeepSORT
    5. Checks virtual tripwires
    6. Sends MQTT alerts to the backend
    7. Dashboard shows real-time alerts
=============================================================================
"""

import os
import sys
import cv2
import time
import argparse
import yaml
import numpy as np
from pathlib import Path
from loguru import logger

# Resolve project root
PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from src.modules.ingestion import CLAHEEnhancer, FrameBuffer
from src.modules.detector import InferenceEngine
from src.modules.threat import (
    ThreatEngine, Tripwire, RestrictedZone,
    MQTTPublisher,
)


def load_config(config_path: str) -> dict:
    path = Path(config_path)
    if not path.is_absolute():
        path = PROJECT_ROOT / path
    with open(path, 'r') as f:
        return yaml.safe_load(f)


def draw_overlays(frame, detections, inference_ms, fps, frame_num):
    """Draw bounding boxes, track IDs, and HUD on image."""
    annotated = frame.copy()

    for det in detections:
        x1, y1, x2, y2 = det.bbox
        colour = (0, 0, 255) if det.class_label == "Human" else (0, 165, 255)

        cv2.rectangle(annotated, (x1, y1), (x2, y2), colour, 2)

        label = f"{det.class_label}"
        if det.track_id is not None:
            label += f" #{det.track_id}"
        label += f" {det.confidence:.0%}"

        (tw, th), _ = cv2.getTextSize(label, cv2.FONT_HERSHEY_SIMPLEX, 0.5, 1)
        cv2.rectangle(annotated, (x1, y1 - th - 8), (x1 + tw + 4, y1), colour, -1)
        cv2.putText(annotated, label, (x1 + 2, y1 - 4),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.5, (255, 255, 255), 1, cv2.LINE_AA)

    # HUD
    hud = [
        f"FPS: {fps:.1f}",
        f"Inference: {inference_ms:.1f} ms",
        f"Objects: {len(detections)}",
        f"Frame: {frame_num}",
    ]
    for i, line in enumerate(hud):
        cv2.putText(annotated, line, (10, 25 + i * 22),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0, 255, 0), 2, cv2.LINE_AA)

    return annotated


def main():
    parser = argparse.ArgumentParser(description="Edge Node - Video File Mode")
    parser.add_argument("--video", "-v", type=str, help="Path to video file (MP4, AVI, etc)")
    parser.add_argument("--webcam", action="store_true", help="Use webcam (camera index 0)")
    parser.add_argument("--config", "-c", type=str, default="config/edge_config.yaml")
    parser.add_argument("--no-preview", action="store_true", help="Disable preview window")
    parser.add_argument("--loop", action="store_true", help="Loop video when it ends")
    args = parser.parse_args()

    if not args.video and not args.webcam:
        print("ERROR: Provide --video <path> or --webcam")
        print()
        print("Examples:")
        print("  python src/run_video.py --video test_footage/test_video.mp4")
        print("  python src/run_video.py --webcam")
        print("  python src/run_video.py --video test_footage/test_video.mp4 --loop")
        sys.exit(1)

    # Load config
    config = load_config(args.config)

    # Setup logging
    logger.remove()
    logger.add(sys.stderr, level="INFO",
               format="<green>{time:HH:mm:ss}</green> | <level>{level: <8}</level> | {message}")

    # -------------------------------------------------------
    # Open video source
    # -------------------------------------------------------
    if args.webcam:
        source = 0
        logger.info("Opening WEBCAM (index 0)...")
    else:
        video_path = Path(args.video)
        if not video_path.is_absolute():
            video_path = PROJECT_ROOT / video_path
        if not video_path.exists():
            logger.error(f"Video file not found: {video_path}")
            sys.exit(1)
        source = str(video_path)
        logger.info(f"Opening video: {video_path}")

    cap = cv2.VideoCapture(source)
    if not cap.isOpened():
        logger.error("Failed to open video source!")
        sys.exit(1)

    src_fps = cap.get(cv2.CAP_PROP_FPS) or 30.0
    src_w = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
    src_h = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
    total_frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))

    logger.info(f"Source: {src_w}x{src_h} @ {src_fps:.1f} FPS | Total frames: {total_frames}")

    # -------------------------------------------------------
    # Initialize modules
    # -------------------------------------------------------
    inference_cfg = config.get("inference", {})
    model_path = inference_cfg.get("model_path", "models/yolov8n_openvino_int8/yolov8n.xml")
    if not Path(model_path).is_absolute():
        model_path = str(PROJECT_ROOT / model_path)

    # CLAHE enhancer
    preproc = config.get("preprocessing", {})
    enhancer = CLAHEEnhancer(
        clip_limit=preproc.get("clahe_clip_limit", 3.0),
        tile_size=tuple(preproc.get("clahe_tile_size", [8, 8])),
    )

    # Inference engine (YOLOv8 + DeepSORT)
    tracking_cfg = config.get("tracking", {})
    engine = InferenceEngine(
        model_path=model_path,
        confidence_threshold=inference_cfg.get("confidence_threshold", 0.45),
        nms_threshold=inference_cfg.get("nms_threshold", 0.5),
        input_size=tuple(inference_cfg.get("input_size", [640, 640])),
        device=inference_cfg.get("device", "CPU"),
        tracker_max_age=tracking_cfg.get("max_age", 30),
        tracker_n_init=tracking_cfg.get("n_init", 3),
    )

    # MQTT publisher
    mqtt_cfg = config.get("mqtt", {})
    mqtt_pub = MQTTPublisher(
        broker_host=mqtt_cfg.get("broker_host", "localhost"),
        broker_port=mqtt_cfg.get("broker_port", 1883),
    )
    mqtt_ok = mqtt_pub.connect()
    if mqtt_ok:
        logger.info("MQTT connected - alerts will be sent to dashboard")
    else:
        logger.warning("MQTT not connected - alerts will be logged only")

    # Threat engine (tripwires)
    camera_id = config.get("camera", {}).get("id", "CAM_01")
    tripwires = []
    for w in config.get("tripwires", []):
        tripwires.append(Tripwire(name=w["name"], p1=tuple(w["p1"]), p2=tuple(w["p2"])))
    zones = []
    for z in config.get("zones", []):
        zones.append(RestrictedZone(name=z["name"], vertices=[tuple(v) for v in z["vertices"]]))

    threat = ThreatEngine(
        camera_id=camera_id,
        tripwires=tripwires,
        zones=zones,
        mqtt_publisher=mqtt_pub,
        mqtt_topic=mqtt_cfg.get("topic_prefix", "surveillance/alerts"),
        cooldown_seconds=config.get("threat", {}).get("cooldown_seconds", 10.0),
    )

    # -------------------------------------------------------
    # Main loop
    # -------------------------------------------------------
    logger.info("=" * 60)
    logger.info("  EDGE NODE - VIDEO FILE MODE")
    logger.info(f"  Source: {'WEBCAM' if args.webcam else args.video}")
    logger.info(f"  Model: {model_path}")
    logger.info(f"  Tripwires: {len(tripwires)} | Zones: {len(zones)}")
    logger.info(f"  Preview: {'OFF' if args.no_preview else 'ON'}")
    logger.info(f"  Loop: {'YES' if args.loop else 'NO'}")
    logger.info("  Press 'q' to quit")
    logger.info("=" * 60)

    frame_count = 0
    fps_counter = 0
    fps_timer = time.monotonic()
    display_fps = 0.0

    # Frame skip: process every Nth frame to maintain speed
    process_every = max(1, int(src_fps / 10))  # Target ~10 FPS processing
    logger.info(f"Processing every {process_every} frame(s) for ~{src_fps / process_every:.0f} FPS")

    while True:
        ret, frame = cap.read()

        if not ret:
            if args.loop:
                logger.info("Video ended. Looping...")
                cap.set(cv2.CAP_PROP_POS_FRAMES, 0)
                continue
            else:
                logger.info("Video ended.")
                break

        frame_count += 1

        # Skip frames for performance
        if frame_count % process_every != 0:
            continue

        # CLAHE enhancement (conditional)
        enhanced = frame
        if enhancer.should_enhance(frame, preproc.get("brightness_threshold", 80)):
            enhanced = enhancer.enhance(frame)

        # Inference + tracking
        detections = engine.process_frame(enhanced)

        # Threat evaluation (tripwire check + MQTT publish)
        alerts = threat.evaluate(detections, frame)

        for alert in alerts:
            logger.warning(
                f"ALERT: {alert['class']} track #{alert['track_id']} | "
                f"{alert['breach_type']}: {alert['breach_name']} | "
                f"Score: {alert['threat_score']} | Payload: {alert['payload_size_kb']} KB"
            )

        # FPS calculation
        fps_counter += 1
        elapsed = time.monotonic() - fps_timer
        if elapsed >= 1.0:
            display_fps = fps_counter / elapsed
            fps_counter = 0
            fps_timer = time.monotonic()

            logger.debug(
                f"FPS: {display_fps:.1f} | Inference: {engine.inference_time_ms:.1f} ms | "
                f"Objects: {len(detections)} | Alerts: {threat.total_alerts}"
            )

        # Preview window
        if not args.no_preview:
            display = threat.draw_overlays(enhanced)
            display = draw_overlays(display, detections, engine.inference_time_ms, display_fps, frame_count)
            cv2.imshow("Edge Node - Video Mode", display)

            key = cv2.waitKey(1) & 0xFF
            if key == ord('q'):
                logger.info("Quit signal received.")
                break

    # Cleanup
    cap.release()
    cv2.destroyAllWindows()
    mqtt_pub.disconnect()

    logger.info(f"Done. Processed {frame_count} frames. Total alerts: {threat.total_alerts}")


if __name__ == "__main__":
    main()
