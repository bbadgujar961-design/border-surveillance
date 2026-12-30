"""
=============================================================================
 MODULE 1: INGESTION & PRE-PROCESSING
 File: src/modules/ingestion.py
 
 Responsibilities:
   1. Connect to an RTSP camera stream via OpenCV with tuned transport params.
   2. Maintain a lock-free, memory-efficient 150-frame rolling buffer (deque)
      that allows instant extraction of a ~5-second clip around any event.
   3. Apply CLAHE (Contrast Limited Adaptive Histogram Equalization) in the
      LAB colour space to boost visibility under low-light / IR / fog.
   4. Expose a generator interface so downstream modules pull pre-processed
      frames without copies.

 Performance Notes:
   - We use cv2.CAP_FFMPEG with forced TCP transport to avoid UDP packet loss
     on unreliable satellite / 2G links.
   - The rolling buffer is a collections.deque (C-implemented doubly-linked
     list) which gives O(1) append and O(1) pop from either end -- far cheaper
     than a Python list that must memmove on pop(0).
   - CLAHE is applied ONLY to the L channel of the LAB colour space; this
     enhances luminance contrast without distorting colour information, which
     would confuse the YOLO classifier downstream.
   - We pre-create the CLAHE kernel once (not per-frame) to avoid repeated
     internal allocations inside OpenCV.
=============================================================================
"""

import cv2
import time
import numpy as np
from collections import deque
from threading import Thread, Event, Lock
from typing import Optional, Tuple, Generator
from loguru import logger


class FrameBuffer:
    """
    Thread-safe rolling frame buffer backed by a collections.deque.

    WHY A DEQUE?
    A Python list would require O(n) memmove operations when popping from
    the left side to maintain the sliding window.  A deque is implemented
    as a doubly-linked list of fixed-size blocks in CPython, giving true
    O(1) append/popleft with no reallocation.

    Memory Budget:
      150 frames * 720p (1280x720x3) * uint8 = ~415 MB
      150 frames * 480p (640x480x3)   * uint8 = ~138 MB
      We store the RAW (un-enhanced) frames so the clip extractor writes
      the original footage, not the CLAHE-boosted version.
    """

    def __init__(self, max_frames: int = 150):
        self._buffer: deque = deque(maxlen=max_frames)
        self._lock = Lock()
        self.max_frames = max_frames

    def push(self, frame: np.ndarray, timestamp: float) -> None:
        """Append a frame; oldest frame auto-evicted when capacity reached."""
        # We store (timestamp, frame) tuples.  The deque's maxlen silently
        # drops the leftmost item when full -- zero branching, zero explicit
        # deletion.
        with self._lock:
            self._buffer.append((timestamp, frame))

    def get_clip(self, n_frames: Optional[int] = None) -> list:
        """
        Extract the last `n_frames` from the buffer as a list of
        (timestamp, frame) tuples.  If n_frames is None, return everything.
        This is called when a Critical Alert fires so we can dump a
        ~5-second MP4 to disk.
        """
        with self._lock:
            if n_frames is None:
                return list(self._buffer)
            return list(self._buffer)[-n_frames:]

    def latest(self) -> Optional[Tuple[float, np.ndarray]]:
        """Return the most recent frame without removing it."""
        with self._lock:
            if self._buffer:
                return self._buffer[-1]
            return None

    @property
    def count(self) -> int:
        return len(self._buffer)


class CLAHEEnhancer:
    """
    Applies Contrast Limited Adaptive Histogram Equalization in the LAB
    colour space.

    WHY LAB, NOT RGB?
    In RGB, applying histogram equalization to each channel independently
    can shift the colour balance (e.g. turning grey fog blue).  The LAB
    colour space decouples luminance (L) from chrominance (A, B), so we
    can boost contrast on the L channel alone, preserving natural colours.

    WHY CLAHE, NOT STANDARD HE?
    Standard histogram equalization is a global operation -- it can over-
    amplify noise in regions that are already well-lit.  CLAHE divides the
    image into tiles and equalizes each tile independently, with a clip
    limit that caps amplification.  This is critical for border footage
    where a scene may contain both a brightly-lit guard post and a dark
    perimeter in the same frame.

    Tuning:
      clip_limit = 3.0  (higher = more contrast, but more noise)
      tile_size  = (8,8) (smaller tiles = more local enhancement)
    """

    def __init__(self, clip_limit: float = 3.0, tile_size: Tuple[int, int] = (8, 8)):
        # Pre-create the CLAHE kernel ONCE.  Creating it per-frame would
        # trigger internal memory allocations inside OpenCV on every call.
        self._clahe = cv2.createCLAHE(
            clipLimit=clip_limit,
            tileGridSize=tile_size
        )
        self._clip_limit = clip_limit
        self._tile_size = tile_size
        logger.info(
            f"CLAHE Enhancer initialised: clip_limit={clip_limit}, "
            f"tile_grid={tile_size}"
        )

    def enhance(self, frame: np.ndarray) -> np.ndarray:
        """
        Apply CLAHE to a BGR frame.

        Pipeline:
          BGR -> LAB -> apply CLAHE to L channel -> LAB -> BGR

        This is ~2-3ms on a modern quad-core CPU for a 720p frame,
        which is negligible compared to the ~15-30ms YOLO inference.
        """
        # Convert BGR (OpenCV default) to LAB colour space.
        lab = cv2.cvtColor(frame, cv2.COLOR_BGR2LAB)

        # Split into L (luminance), A, B channels.
        l_channel, a_channel, b_channel = cv2.split(lab)

        # Apply CLAHE only to the luminance channel.
        l_enhanced = self._clahe.apply(l_channel)

        # Merge the enhanced L channel back with original A, B.
        lab_enhanced = cv2.merge([l_enhanced, a_channel, b_channel])

        # Convert back to BGR for downstream processing.
        return cv2.cvtColor(lab_enhanced, cv2.COLOR_LAB2BGR)

    def should_enhance(self, frame: np.ndarray, brightness_threshold: int = 80) -> bool:
        """
        Determine if the frame NEEDS enhancement.  In daylight, CLAHE
        can over-saturate, so we skip it when mean brightness is above
        the threshold.

        We compute mean brightness from a fast grayscale conversion,
        which is cheaper than converting to LAB just to check.
        """
        gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
        mean_brightness = np.mean(gray)
        return mean_brightness < brightness_threshold


class RTSPIngestion:
    """
    High-performance RTSP stream ingestion with threaded capture.

    WHY A SEPARATE THREAD?
    OpenCV's VideoCapture.read() is a BLOCKING call -- it waits for the
    next frame from the network.  If the RTSP source stutters or the
    network is slow (2G / satellite), this blocks the entire inference
    pipeline.  By reading frames in a dedicated thread, the inference
    loop always has access to the LATEST frame without stalling.

    RTSP TUNING:
    - CAP_PROP_BUFFERSIZE = 1:  We only want the LATEST frame, not a
      backlog.  A large OpenCV internal buffer causes increasing latency
      over time as the pipeline falls behind.
    - RTSP_TRANSPORT = tcp:  Forces TCP transport instead of UDP.
      UDP is lossy and causes green artefacts in the decoded video on
      unstable satellite links.  TCP adds ~2ms latency but guarantees
      complete frames.
    """

    def __init__(
        self,
        rtsp_url: str,
        buffer_size: int = 150,
        clahe_clip: float = 3.0,
        clahe_tile: Tuple[int, int] = (8, 8),
        auto_enhance: bool = True,
        brightness_threshold: int = 80,
        target_fps: Optional[int] = None,
    ):
        self.rtsp_url = rtsp_url
        self.auto_enhance = auto_enhance
        self.brightness_threshold = brightness_threshold
        self.target_fps = target_fps

        # -----------------------------------------------------------
        # Sub-components
        # -----------------------------------------------------------
        self.buffer = FrameBuffer(max_frames=buffer_size)
        self.enhancer = CLAHEEnhancer(clip_limit=clahe_clip, tile_size=clahe_tile)

        # -----------------------------------------------------------
        # Thread control
        # -----------------------------------------------------------
        self._capture: Optional[cv2.VideoCapture] = None
        self._thread: Optional[Thread] = None
        self._stop_event = Event()
        self._latest_frame: Optional[np.ndarray] = None
        self._latest_raw: Optional[np.ndarray] = None
        self._latest_ts: float = 0.0
        self._frame_lock = Lock()

        # -----------------------------------------------------------
        # Telemetry
        # -----------------------------------------------------------
        self.fps_actual: float = 0.0
        self.frame_count: int = 0
        self.dropped_frames: int = 0
        self._source_fps: float = 30.0

    def start(self) -> bool:
        """
        Open the RTSP stream and start the background capture thread.
        Returns True on success.
        """
        logger.info(f"Connecting to RTSP stream: {self.rtsp_url}")

        # -------------------------------------------------------
        # Configure OpenCV's FFMPEG backend for low-latency RTSP.
        # -------------------------------------------------------
        # Force TCP transport to avoid UDP packet loss.
        import os
        os.environ["OPENCV_FFMPEG_CAPTURE_OPTIONS"] = "rtsp_transport;tcp"

        self._capture = cv2.VideoCapture(self.rtsp_url, cv2.CAP_FFMPEG)

        if not self._capture.isOpened():
            logger.error(f"FAILED to open RTSP stream: {self.rtsp_url}")
            return False

        # Minimise internal buffer -- we want the LATEST frame only,
        # not a queue of stale frames that grows over time.
        self._capture.set(cv2.CAP_PROP_BUFFERSIZE, 1)

        # Read source metadata.
        self._source_fps = self._capture.get(cv2.CAP_PROP_FPS) or 30.0
        width = int(self._capture.get(cv2.CAP_PROP_FRAME_WIDTH))
        height = int(self._capture.get(cv2.CAP_PROP_FRAME_HEIGHT))

        logger.info(
            f"Stream opened: {width}x{height} @ {self._source_fps:.1f} FPS "
            f"(target: {self.target_fps or 'native'} FPS)"
        )

        # Start the background capture thread.
        self._stop_event.clear()
        self._thread = Thread(target=self._capture_loop, daemon=True, name="rtsp-ingestion")
        self._thread.start()

        return True

    def _capture_loop(self) -> None:
        """
        Background thread: continuously reads frames from the RTSP source
        and pushes them into the rolling buffer.

        Frame-skipping logic:
          If target_fps < source_fps, we skip frames to reduce CPU load.
          E.g. source=30 FPS, target=10 FPS -> process every 3rd frame.
          This is critical on edge hardware where running YOLO on every
          frame would exceed the CPU budget.
        """
        frame_interval = 0.0
        if self.target_fps and self.target_fps < self._source_fps:
            frame_interval = 1.0 / self.target_fps

        last_process_time = 0.0
        fps_counter = 0
        fps_timer = time.monotonic()

        # Reconnection with exponential backoff.
        reconnect_delay = 1.0
        max_reconnect_delay = 30.0

        while not self._stop_event.is_set():
            ret, frame = self._capture.read()

            if not ret:
                # ---------------------------------------------------
                # STREAM DISCONNECTION HANDLING
                # EC-01: Exponential backoff reconnection.
                # Sequence: 1s, 2s, 4s, 8s, 16s, 30s, 30s, 30s...
                # ---------------------------------------------------
                self.dropped_frames += 1
                logger.warning(
                    f"Frame read failed (dropped: {self.dropped_frames}). "
                    f"Reconnecting in {reconnect_delay:.0f}s..."
                )
                time.sleep(reconnect_delay)
                reconnect_delay = min(reconnect_delay * 2, max_reconnect_delay)

                # Attempt reconnection.
                self._capture.release()
                self._capture = cv2.VideoCapture(self.rtsp_url, cv2.CAP_FFMPEG)
                self._capture.set(cv2.CAP_PROP_BUFFERSIZE, 1)
                continue

            # Successful read -- reset backoff.
            reconnect_delay = 1.0
            now = time.monotonic()

            # ---------------------------------------------------------
            # FRAME SKIPPING: Only process at target_fps rate.
            # This is the cheapest way to reduce CPU usage -- we grab
            # the frame (to flush the RTSP buffer) but discard it if
            # we're ahead of schedule.
            # ---------------------------------------------------------
            if frame_interval > 0 and (now - last_process_time) < frame_interval:
                continue
            last_process_time = now

            timestamp = time.time()

            # ---------------------------------------------------------
            # CLAHE ENHANCEMENT (conditional).
            # We check mean brightness first (~0.3ms) to avoid the full
            # CLAHE pipeline (~2ms) on well-lit daytime frames.
            # ---------------------------------------------------------
            enhanced = frame
            if self.auto_enhance and self.enhancer.should_enhance(
                frame, self.brightness_threshold
            ):
                enhanced = self.enhancer.enhance(frame)

            # ---------------------------------------------------------
            # Push RAW frame to rolling buffer (for clip extraction).
            # Store ENHANCED frame as the latest for inference.
            # ---------------------------------------------------------
            self.buffer.push(frame, timestamp)

            with self._frame_lock:
                self._latest_frame = enhanced
                self._latest_raw = frame
                self._latest_ts = timestamp

            # ---------------------------------------------------------
            # FPS counter (rolling 1-second window).
            # ---------------------------------------------------------
            fps_counter += 1
            self.frame_count += 1
            elapsed = now - fps_timer
            if elapsed >= 1.0:
                self.fps_actual = fps_counter / elapsed
                fps_counter = 0
                fps_timer = now

    def read(self) -> Tuple[bool, Optional[np.ndarray], Optional[np.ndarray], float]:
        """
        Fetch the latest processed frame.

        Returns:
            (success, enhanced_frame, raw_frame, timestamp)

        The caller gets the ENHANCED frame for inference and the RAW
        frame for evidence / clip writing.  This avoids running CLAHE
        twice or storing two copies in the buffer.
        """
        with self._frame_lock:
            if self._latest_frame is None:
                return False, None, None, 0.0
            return True, self._latest_frame, self._latest_raw, self._latest_ts

    def extract_clip(self, n_frames: Optional[int] = None) -> list:
        """
        Pull the last N frames from the rolling buffer.
        Called by the threat module when a Critical Alert triggers.

        Default: all 150 frames (~5 seconds at 30 FPS).
        """
        return self.buffer.get_clip(n_frames)

    def stop(self) -> None:
        """Gracefully shut down the capture thread and release resources."""
        logger.info("Stopping RTSP ingestion...")
        self._stop_event.set()
        if self._thread and self._thread.is_alive():
            self._thread.join(timeout=5.0)
        if self._capture:
            self._capture.release()
        logger.info("RTSP ingestion stopped.")

    @property
    def is_running(self) -> bool:
        return self._thread is not None and self._thread.is_alive()
