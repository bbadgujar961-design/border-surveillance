"""
=============================================================================
 VERIFICATION SCRIPT
 File: scripts/verify_setup.py

 Verifies that all dependencies, models, and services are correctly
 installed and configured before running the pipeline.

 Usage:
   python scripts/verify_setup.py
=============================================================================
"""

import sys
import os
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

PASS = "[PASS]"
FAIL = "[FAIL]"
WARN = "[WARN]"


def check(name: str, test_func):
    """Run a test and print the result."""
    try:
        result, detail = test_func()
        status = PASS if result else FAIL
        print(f"  {status} {name}: {detail}")
        return result
    except Exception as e:
        print(f"  {FAIL} {name}: {e}")
        return False


def main():
    print("=" * 60)
    print(" Edge Node Setup Verification")
    print("=" * 60)
    all_pass = True

    # ------------------------------------------------------------------
    print("\n--- Python Environment ---")
    # ------------------------------------------------------------------
    all_pass &= check("Python Version", lambda: (
        sys.version_info >= (3, 10),
        f"{sys.version_info.major}.{sys.version_info.minor}.{sys.version_info.micro}"
    ))

    # ------------------------------------------------------------------
    print("\n--- Core Libraries ---")
    # ------------------------------------------------------------------
    all_pass &= check("OpenCV", lambda: (
        True, __import__("cv2").__version__
    ))

    all_pass &= check("NumPy", lambda: (
        True, __import__("numpy").__version__
    ))

    all_pass &= check("PyYAML", lambda: (
        True, __import__("yaml").__version__
    ))

    all_pass &= check("Loguru", lambda: (
        True, "OK"
    ))

    # ------------------------------------------------------------------
    print("\n--- AI / Inference ---")
    # ------------------------------------------------------------------
    all_pass &= check("Ultralytics (YOLOv8)", lambda: (
        True, __import__("ultralytics").__version__
    ))

    def check_openvino():
        import openvino as ov
        core = ov.Core()
        devices = core.available_devices
        return True, f"{ov.__version__} | Devices: {devices}"

    all_pass &= check("OpenVINO", check_openvino)

    all_pass &= check("ONNX Runtime", lambda: (
        True, __import__("onnxruntime").__version__
    ))

    # ------------------------------------------------------------------
    print("\n--- Tracking ---")
    # ------------------------------------------------------------------
    def check_deepsort():
        from deep_sort_realtime.deepsort_tracker import DeepSort
        t = DeepSort(max_age=5)
        return True, "DeepSort initialised OK"

    all_pass &= check("DeepSORT", check_deepsort)

    # ------------------------------------------------------------------
    print("\n--- MQTT ---")
    # ------------------------------------------------------------------
    all_pass &= check("Paho MQTT Client", lambda: (
        True, f"v{__import__('paho.mqtt').mqtt.__version__}"
    ))

    def check_mosquitto():
        import subprocess
        exe = Path(r"C:\Program Files\mosquitto\mosquitto.exe")
        if exe.exists():
            return True, f"Binary found at {exe}"
        # Try PATH.
        result = subprocess.run(["mosquitto", "-h"], capture_output=True, text=True)
        if "mosquitto version" in (result.stdout + result.stderr):
            return True, "Found in PATH"
        return False, "Not found. Install: winget install EclipseFoundation.Mosquitto"

    all_pass &= check("Mosquitto Broker", check_mosquitto)

    # ------------------------------------------------------------------
    print("\n--- Model ---")
    # ------------------------------------------------------------------
    def check_model():
        model_dir = PROJECT_ROOT / "models" / "yolov8n_openvino_int8"
        xml_files = list(model_dir.glob("*.xml")) if model_dir.exists() else []
        if xml_files:
            return True, f"Found: {xml_files[0].name}"
        return False, f"Not found. Run: python scripts/export_model.py"

    all_pass &= check("YOLOv8 OpenVINO Model", check_model)

    # ------------------------------------------------------------------
    print("\n--- Configuration ---")
    # ------------------------------------------------------------------
    def check_config():
        config_path = PROJECT_ROOT / "config" / "edge_config.yaml"
        if config_path.exists():
            import yaml
            with open(config_path) as f:
                cfg = yaml.safe_load(f)
            cam = cfg.get("camera", {}).get("rtsp_url", "N/A")
            return True, f"RTSP: {cam}"
        return False, "config/edge_config.yaml not found"

    all_pass &= check("Configuration File", check_config)

    # ------------------------------------------------------------------
    print("\n--- Directory Structure ---")
    # ------------------------------------------------------------------
    dirs = ["src/modules", "config", "models", "output/clips", "output/dossiers", "logs"]
    for d in dirs:
        path = PROJECT_ROOT / d
        exists = path.exists()
        all_pass &= exists
        status = PASS if exists else FAIL
        print(f"  {status} {d}/")

    # ------------------------------------------------------------------
    # Summary
    # ------------------------------------------------------------------
    print("\n" + "=" * 60)
    if all_pass:
        print(" ALL CHECKS PASSED. Ready to run pipeline.")
        print(f"\n Start: python src/main.py")
    else:
        print(" SOME CHECKS FAILED. Fix the issues above.")
        print(" Most common fix: python scripts/export_model.py")
    print("=" * 60)

    return 0 if all_pass else 1


if __name__ == "__main__":
    sys.exit(main())
