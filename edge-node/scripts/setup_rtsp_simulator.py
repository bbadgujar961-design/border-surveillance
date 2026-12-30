"""
=============================================================================
 RTSP SIMULATOR SETUP
 File: scripts/setup_rtsp_simulator.py

 Sets up MediaMTX (formerly rtsp-simple-server) to simulate an RTSP camera
 feed from local video files.  This is essential for development without
 access to physical cameras.

 Usage:
   python scripts/setup_rtsp_simulator.py

 This script:
   1. Downloads MediaMTX (portable binary, no install needed).
   2. Creates a configuration file.
   3. Prints the exact FFmpeg command to push a video file to the server.
   4. Prints the RTSP URL to use in edge_config.yaml.

 After running this script, execute the FFmpeg command in a separate
 terminal to begin streaming test footage.
=============================================================================
"""

import os
import sys
import platform
import urllib.request
import zipfile
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent


def setup_mediamtx():
    """Download and configure MediaMTX RTSP server."""

    tools_dir = PROJECT_ROOT / "tools"
    tools_dir.mkdir(exist_ok=True)

    system = platform.system().lower()
    arch = platform.machine().lower()

    # Determine the correct binary URL.
    version = "v1.9.3"
    if system == "windows":
        if "64" in arch or "amd64" in arch:
            filename = f"mediamtx_{version}_windows_amd64.zip"
        else:
            filename = f"mediamtx_{version}_windows_amd64.zip"
    elif system == "linux":
        if "arm" in arch or "aarch" in arch:
            filename = f"mediamtx_{version}_linux_arm64v8.tar.gz"
        else:
            filename = f"mediamtx_{version}_linux_amd64.tar.gz"
    elif system == "darwin":
        filename = f"mediamtx_{version}_darwin_amd64.tar.gz"
    else:
        print(f"Unsupported OS: {system}")
        sys.exit(1)

    url = f"https://github.com/bluenviron/mediamtx/releases/download/{version}/{filename}"
    download_path = tools_dir / filename
    extract_dir = tools_dir / "mediamtx"

    # Check if already downloaded.
    exe_name = "mediamtx.exe" if system == "windows" else "mediamtx"
    exe_path = extract_dir / exe_name

    if exe_path.exists():
        print(f"MediaMTX already exists at: {exe_path}")
    else:
        print(f"Downloading MediaMTX {version}...")
        print(f"URL: {url}")

        try:
            urllib.request.urlretrieve(url, str(download_path))
            print("Download complete.")
        except Exception as e:
            print(f"Download failed: {e}")
            print(f"\nManual download: {url}")
            print(f"Extract to: {extract_dir}")
            return

        # Extract.
        extract_dir.mkdir(exist_ok=True)
        print("Extracting...")

        if filename.endswith(".zip"):
            with zipfile.ZipFile(download_path, 'r') as zf:
                zf.extractall(extract_dir)
        else:
            import tarfile
            with tarfile.open(download_path, 'r:gz') as tf:
                tf.extractall(extract_dir)

        # Clean up.
        download_path.unlink()
        print(f"Extracted to: {extract_dir}")

    # Print instructions.
    test_footage_dir = PROJECT_ROOT / "test_footage"

    print("\n" + "=" * 70)
    print(" RTSP SIMULATOR READY")
    print("=" * 70)

    print(f"""
STEP 1: Place a test video in:
  {test_footage_dir}

  Recommended test videos (free, public domain):
  - VIRAT dataset: https://viratdata.org/
  - MOT Challenge: https://motchallenge.net/
  - Or any MP4 CCTV footage you have.

STEP 2: Start MediaMTX server:
  cd {extract_dir}
  ./{exe_name}

  (The server starts on port 8554 by default.)

STEP 3: In a SEPARATE terminal, push video to the RTSP server using FFmpeg:

  ffmpeg -re -stream_loop -1 -i "{test_footage_dir}\\test_video.mp4" -c copy -f rtsp rtsp://localhost:8554/stream

  Explanation:
    -re             : Read input at native frame rate (real-time simulation).
    -stream_loop -1 : Loop the video infinitely.
    -i <file>       : Input video file.
    -c copy         : Copy codec (no re-encoding, fast).
    -f rtsp         : Output format is RTSP.
    rtsp://...      : Push to MediaMTX on localhost.

  If your video codec is not RTSP-compatible, re-encode:
  ffmpeg -re -stream_loop -1 -i "{test_footage_dir}\\test_video.mp4" -c:v libx264 -preset ultrafast -tune zerolatency -f rtsp rtsp://localhost:8554/stream

STEP 4: Verify the stream:
  ffplay rtsp://localhost:8554/stream

STEP 5: Update config/edge_config.yaml:
  camera:
    rtsp_url: "rtsp://localhost:8554/stream"

Then start the edge pipeline:
  python src/main.py
""")


if __name__ == "__main__":
    setup_mediamtx()
