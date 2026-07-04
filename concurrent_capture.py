"""
Concurrent RGB + Depth capture for Astra Pro.
- RGB via OpenCV on separate /dev/video device
- Depth via C++ subprocess with 0xDEADBEEF marker framing
- Non-blocking concurrent reads via background thread + queue
"""

import subprocess
import struct
import threading
import queue
import numpy as np
import cv2
import time
import logging
import select
import os
from collections import deque
from typing import Tuple, Optional
from dataclasses import dataclass

logger = logging.getLogger(__name__)

# Constants
MARKER = b'\xEF\xBE\xAD\xDE'  # 0xDEADBEEF in little-endian
MARKER_LEN = len(MARKER)
FRAME_HEADER_SIZE = 20  # stream_type, width, height, data_size, crc32 (5 x uint32)


def probe_rgb_device():
    """
    Test /dev/video0 through /dev/video3 to find the Astra Pro RGB stream.
    Returns (device_path, device_index, frame_shape) or (None, None, None) if not found.
    """
    for i in range(4):
        device_path = f"/dev/video{i}"
        try:
            cap = cv2.VideoCapture(device_path)
            if not cap.isOpened():
                continue

            # Try to read a frame
            ret, frame = cap.read()
            if ret and frame is not None:
                h, w = frame.shape[:2]
                cap.release()
                print(f"✓ Found Astra Pro RGB on {device_path}, shape: ({h}, {w})")
                return device_path, i, (h, w)
            cap.release()
        except Exception as e:
            pass

    print("✗ No valid RGB device found on /dev/video0-3")
    return None, None, None


def get_next_depth_frame(stream, timeout=1.0, debug=False) -> Optional[np.ndarray]:
    """
    Read a single depth frame using select() for non-blocking I/O.
    Prevents deadlocks when subprocess buffer fills.

    Args:
        stream: subprocess stdout as binary stream
        timeout: max seconds to wait for complete frame
        debug: print debug messages

    Returns:
        numpy array (uint16, shape (height, width)) or None
    """
    try:
        fd = stream.fileno()
        start_time = time.time()
        bytes_scanned = 0
        window = b''

        # Find start marker
        while True:
            elapsed = time.time() - start_time
            if elapsed > timeout:
                logger.warning(f"[get_next_depth_frame] TIMEOUT (stage: MARKER_SEARCH) after {bytes_scanned} bytes, window={window.hex() if window else 'empty'}")
                return None

            # Use select() with timeout to prevent blocking
            remaining = timeout - elapsed
            if remaining <= 0:
                logger.warning(f"[get_next_depth_frame] TIMEOUT (stage: MARKER_SEARCH) before select() call")
                return None

            ready, _, _ = select.select([fd], [], [], remaining)
            if not ready:
                logger.warning(f"[get_next_depth_frame] select() timeout (stage: MARKER_SEARCH) after {bytes_scanned} bytes")
                return None

            try:
                byte = stream.read(1)
                if not byte:
                    logger.warning(f"[get_next_depth_frame] EOF (stage: MARKER_SEARCH) after {bytes_scanned} bytes")
                    return None
            except Exception as e:
                logger.error(f"[get_next_depth_frame] read error (stage: MARKER_SEARCH): {e}")
                return None

            bytes_scanned += 1
            window += byte
            if len(window) > MARKER_LEN:
                window = window[-MARKER_LEN:]

            if window == MARKER:
                if debug:
                    logger.info(f"[get_next_depth_frame] ✓ Found marker after {bytes_scanned} bytes")
                break

        # Read header with select()
        header_data = b''
        while len(header_data) < FRAME_HEADER_SIZE:
            elapsed = time.time() - start_time
            if elapsed > timeout:
                logger.warning(f"[get_next_depth_frame] TIMEOUT (stage: HEADER_READ) got {len(header_data)}/{FRAME_HEADER_SIZE} bytes")
                return None

            remaining = timeout - elapsed
            if remaining <= 0:
                logger.warning(f"[get_next_depth_frame] TIMEOUT (stage: HEADER_READ) before select() call")
                return None

            ready, _, _ = select.select([fd], [], [], remaining)
            if not ready:
                logger.warning(f"[get_next_depth_frame] select() timeout (stage: HEADER_READ) got {len(header_data)}/{FRAME_HEADER_SIZE} bytes")
                return None

            chunk = stream.read(FRAME_HEADER_SIZE - len(header_data))
            if not chunk:
                logger.warning(f"[get_next_depth_frame] EOF (stage: HEADER_READ) got {len(header_data)}/{FRAME_HEADER_SIZE} bytes")
                return None
            header_data += chunk

        stream_type, width, height, data_size, crc32_value = struct.unpack('<IIIII', header_data)

        if stream_type not in (0, 1) or width <= 0 or height <= 0 or data_size <= 0 or data_size > 10_000_000:
            logger.warning(f"[get_next_depth_frame] Invalid header: stream_type={stream_type}, w={width}, h={height}, size={data_size}")
            return None

        # Read payload with select()
        payload = b''
        while len(payload) < data_size:
            elapsed = time.time() - start_time
            if elapsed > timeout:
                logger.warning(f"[get_next_depth_frame] TIMEOUT (stage: PAYLOAD_READ) got {len(payload)}/{data_size} bytes")
                return None

            remaining = timeout - elapsed
            if remaining <= 0:
                logger.warning(f"[get_next_depth_frame] TIMEOUT (stage: PAYLOAD_READ) before select() call")
                return None

            ready, _, _ = select.select([fd], [], [], remaining)
            if not ready:
                logger.warning(f"[get_next_depth_frame] select() timeout (stage: PAYLOAD_READ) got {len(payload)}/{data_size} bytes")
                return None

            to_read = min(data_size - len(payload), 8192)
            chunk = stream.read(to_read)
            if not chunk:
                logger.warning(f"[get_next_depth_frame] EOF (stage: PAYLOAD_READ) got {len(payload)}/{data_size} bytes")
                return None
            payload += chunk

        # Read end marker with select()
        end_marker = b''
        while len(end_marker) < 4:
            elapsed = time.time() - start_time
            if elapsed > timeout:
                logger.warning(f"[get_next_depth_frame] TIMEOUT (stage: END_MARKER_READ) got {len(end_marker)}/4 bytes")
                return None

            remaining = timeout - elapsed
            if remaining <= 0:
                logger.warning(f"[get_next_depth_frame] TIMEOUT (stage: END_MARKER_READ) before select() call")
                return None

            ready, _, _ = select.select([fd], [], [], remaining)
            if not ready:
                logger.warning(f"[get_next_depth_frame] select() timeout (stage: END_MARKER_READ) got {len(end_marker)}/4 bytes")
                return None

            chunk = stream.read(4 - len(end_marker))
            if not chunk:
                logger.warning(f"[get_next_depth_frame] EOF (stage: END_MARKER_READ) got {len(end_marker)}/4 bytes")
                return None
            end_marker += chunk

        if end_marker != MARKER:
            logger.warning(f"[get_next_depth_frame] Invalid end marker: got {end_marker.hex()}, expected {MARKER.hex()}")
            return None

        frame = np.frombuffer(payload, dtype=np.uint16).reshape(height, width)
        if debug:
            logger.info(f"[get_next_depth_frame] ✓ Frame complete: {height}x{width}, {len(payload)} bytes")
        return frame

    except Exception as e:
        logger.error(f"[get_next_depth_frame] exception: {e}")
        return None


class DepthFrameReader(threading.Thread):
    """
    Background thread to read depth frames from subprocess into a queue.
    Prevents blocking the main loop when either stream is slow.
    Auto-restarts subprocess if it crashes.
    """
    def __init__(self, depth_process, queue_obj, wrapper_path=None, max_queue_size=2):
        super().__init__(daemon=True)
        self.depth_process = depth_process
        self.queue_obj = queue_obj
        self.wrapper_path = wrapper_path
        self.max_queue_size = max_queue_size
        self.running = True
        self.frame_count = 0
        self.error_count = 0
        self.timeout_count = 0
        self.total_bytes_read = 0
        self.start_time = time.time()
        self.last_frame_time = None
        self.thread_state = "initializing"  # initializing, running, stalled, error, stopped

    def run(self):
        """Read frames from subprocess and enqueue them."""
        print(f"[DepthReader] Thread started, PID {self.depth_process.pid}")
        self.thread_state = "running"
        last_report = time.time()
        debug_first_frames = 3
        stall_check_interval = 2.0
        last_stall_check = time.time()
        restart_attempts = 0
        max_restart_attempts = 5
        stall_restart_time = None

        while self.running:
            # Check if subprocess is still alive
            if self.depth_process.poll() is not None:
                print(f"[DepthReader] ⚠️  Subprocess died (exit code: {self.depth_process.returncode}), attempting restart...")
                if restart_attempts < max_restart_attempts and self.wrapper_path:
                    restart_attempts += 1
                    time.sleep(1 * restart_attempts)  # Exponential backoff: 1s, 2s, 3s, etc.
                    try:
                        self.depth_process = subprocess.Popen(
                            [self.wrapper_path],
                            stdout=subprocess.PIPE,
                            stderr=subprocess.PIPE,
                            bufsize=0
                        )
                        print(f"[DepthReader] ✓ Subprocess restarted (attempt {restart_attempts}), new PID {self.depth_process.pid}")
                        restart_attempts = 0
                        stall_restart_time = None
                        self.frame_count = 0
                        continue
                    except Exception as e:
                        print(f"[DepthReader] ✗ Failed to restart subprocess: {e}")
                        continue
                else:
                    print(f"[DepthReader] ✗ Subprocess restart failed or no wrapper_path, giving up")
                    self.thread_state = "error"
                    break

            debug = (self.frame_count < debug_first_frames)
            frame_start = time.time()
            frame = get_next_depth_frame(self.depth_process.stdout, timeout=2.0, debug=debug)
            frame_duration = time.time() - frame_start

            if frame is not None:
                self.frame_count += 1
                self.total_bytes_read += frame.nbytes
                self.last_frame_time = time.time()
                self.thread_state = "running"

                # Get queue size before putting
                queue_size_before = self.queue_obj.qsize()

                # Keep queue bounded (discard oldest if full)
                try:
                    self.queue_obj.put_nowait(frame)
                except queue.Full:
                    try:
                        self.queue_obj.get_nowait()
                    except queue.Empty:
                        pass
                    self.queue_obj.put_nowait(frame)

                queue_size_after = self.queue_obj.qsize()

                if debug:
                    print(f"[DepthReader] Frame {self.frame_count}: {frame_duration*1000:.1f}ms read, queue {queue_size_before}→{queue_size_after}")

                # Periodic status report
                now = time.time()
                if now - last_report > 5.0:
                    elapsed = now - self.start_time
                    fps = self.frame_count / elapsed if elapsed > 0 else 0
                    mbps = (self.total_bytes_read / (1024 * 1024)) / elapsed if elapsed > 0 else 0
                    print(f"[DepthReader] ✓ {self.frame_count} frames, {fps:.1f} fps, {mbps:.1f} MB/s, errors {self.error_count}, timeouts {self.timeout_count}, queue_size {queue_size_after}")
                    last_report = now
            else:
                self.error_count += 1
                # Check if this was a timeout
                if frame_duration >= 1.9:  # Close to 2.0s timeout
                    self.timeout_count += 1
                    if self.timeout_count % 100 == 0:
                        logger.warning(f"[DepthReader] ⚠️  {self.timeout_count} timeouts so far (subprocess alive: {self.depth_process.poll() is None})")

                # Stall detection: if no frame for 10+ seconds, kill subprocess and restart
                now = time.time()
                if self.last_frame_time and (now - self.last_frame_time) > 10.0:
                    self.thread_state = "stalled"
                    if stall_restart_time is None:
                        stall_restart_time = now
                        print(f"[DepthReader] ⚠️  STALLED: no frame for {now - self.last_frame_time:.1f}s, will force restart...")
                        try:
                            self.depth_process.terminate()
                            time.sleep(0.5)
                            if self.depth_process.poll() is None:
                                print(f"[DepthReader] Force killing subprocess...")
                                self.depth_process.kill()
                        except Exception as e:
                            print(f"[DepthReader] Error terminating subprocess: {e}")
                elif self.last_frame_time and (now - self.last_frame_time) > stall_check_interval:
                    self.thread_state = "stalled"
                    if now - last_stall_check > 2.0:
                        print(f"[DepthReader] ⚠️  STALLED: no frame for {now - self.last_frame_time:.1f}s, subprocess alive: {self.depth_process.poll() is None}")
                        last_stall_check = now

            # Minimal sleep to prevent CPU spin
            time.sleep(0.001)

        # Thread exited loop
        if not self.running:
            self.thread_state = "stopped"
        else:
            self.thread_state = "error"
        print(f"[DepthReader] Thread stopped (state: {self.thread_state}, frames: {self.frame_count}, errors: {self.error_count})")

    def stop(self):
        """Signal thread to stop."""
        self.running = False

    def get_state(self) -> dict:
        """Return current diagnostic state."""
        elapsed = time.time() - self.start_time
        fps = self.frame_count / elapsed if elapsed > 0 else 0
        queue_size = self.queue_obj.qsize()
        time_since_last = time.time() - self.last_frame_time if self.last_frame_time else None

        return {
            "frame_count": self.frame_count,
            "error_count": self.error_count,
            "timeout_count": self.timeout_count,
            "fps": round(fps, 1),
            "queue_size": queue_size,
            "thread_state": self.thread_state,
            "subprocess_alive": self.depth_process.poll() is None,
            "time_since_last_frame": round(time_since_last, 2) if time_since_last else None,
            "uptime": round(elapsed, 1)
        }


def start_capture_system(depth_wrapper_path: str) -> Tuple:
    """
    Initialize both RGB and depth streams.

    Args:
        depth_wrapper_path: path to compiled depth wrapper executable

    Returns:
        (rgb_cap, depth_process, depth_queue, rgb_device_index, depth_reader_thread)

    Raises:
        RuntimeError if initialization fails
    """
    # Find and open RGB camera
    rgb_path, rgb_idx, rgb_shape = probe_rgb_device()
    if rgb_idx is None:
        raise RuntimeError("Could not find Astra Pro RGB device")

    rgb_cap = cv2.VideoCapture(rgb_idx)
    if not rgb_cap.isOpened():
        raise RuntimeError(f"Failed to open RGB device at index {rgb_idx}")

    rgb_cap.set(cv2.CAP_PROP_FRAME_WIDTH, 1280)
    rgb_cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 720)

    actual_w = rgb_cap.get(cv2.CAP_PROP_FRAME_WIDTH)
    actual_h = rgb_cap.get(cv2.CAP_PROP_FRAME_HEIGHT)
    print(f"[RGB] Requested 1280x720, got {actual_w:.0f}x{actual_h:.0f}")

    # Start depth wrapper subprocess (unbuffered stdout for live data)
    try:
        depth_process = subprocess.Popen(
            [depth_wrapper_path],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            bufsize=0  # Unbuffered for immediate frame data
        )
    except Exception as e:
        rgb_cap.release()
        raise RuntimeError(f"Failed to start depth wrapper: {e}")

    # Start background depth reader thread
    depth_queue = queue.Queue(maxsize=8)
    depth_reader = DepthFrameReader(depth_process, depth_queue, wrapper_path=depth_wrapper_path, max_queue_size=8)
    depth_reader.start()

    print(f"✓ Capture system initialized")
    print(f"  RGB: {rgb_path} (index {rgb_idx}, shape {rgb_shape})")
    print(f"  Depth: subprocess PID {depth_process.pid}")

    return rgb_cap, depth_process, depth_queue, rgb_idx, depth_reader


def read_frame_with_timeout(cap, timeout_seconds=2.0):
    """
    Read one frame from OpenCV VideoCapture with timeout.
    Returns (success, frame) where success=False if timeout/error.
    Uses threading to avoid blocking indefinitely on camera I/O.

    Args:
        cap: cv2.VideoCapture object
        timeout_seconds: Maximum time to wait for frame (default 2.0s)

    Returns:
        (ret, frame) tuple where:
        - ret: True if frame was successfully read, False if timeout or error
        - frame: numpy array if ret=True, else None
    """
    import threading

    result = {'ret': False, 'frame': None}

    def read_thread():
        try:
            result['ret'], result['frame'] = cap.read()
        except Exception as e:
            logger.error(f"[read_frame_with_timeout] Exception in read thread: {e}")
            result['ret'] = False
            result['frame'] = None

    thread = threading.Thread(target=read_thread, daemon=True)
    thread.start()
    thread.join(timeout=timeout_seconds)

    # If thread still alive after timeout, frame read hung
    if thread.is_alive():
        logger.warning(f"[read_frame_with_timeout] RGB read timeout after {timeout_seconds}s")
        return False, None

    return result['ret'], result['frame']


def capture_frame(rgb_cap, depth_queue) -> Tuple[Optional[np.ndarray], Optional[np.ndarray], Tuple[float, Optional[float]]]:
    """
    Capture one frame from each stream (non-blocking depth).

    The RGB read may block briefly on camera I/O, but the depth read
    is non-blocking (reads from queue filled by background thread).

    Args:
        rgb_cap: cv2.VideoCapture object
        depth_queue: queue.Queue containing depth frames from background reader

    Returns:
        (color_frame, depth_frame, (rgb_timestamp, depth_timestamp))
        color_frame: numpy array (BGR, uint8) or None
        depth_frame: numpy array (uint16) or None
        timestamps: (rgb_timestamp, depth_timestamp) where depth_timestamp is None if no frame ready
    """
    rgb_ts = time.time()
    ret_rgb, color_frame = read_frame_with_timeout(rgb_cap, timeout_seconds=2.0)

    depth_frame = None
    depth_ts = None
    queue_size_before = depth_queue.qsize()

    try:
        depth_frame = depth_queue.get_nowait()
        depth_ts = time.time()
        queue_size_after = depth_queue.qsize()
        logger.info(f"[capture_frame] ✓ Got depth frame: shape={depth_frame.shape if depth_frame is not None else None}, queue {queue_size_before}→{queue_size_after}")
    except queue.Empty:
        logger.debug(f"[capture_frame] ⚠️  Depth queue empty (size: {queue_size_before})")
        depth_frame = None
    except Exception as e:
        logger.error(f"[capture_frame] ✗ Error reading depth queue: {e}")
        depth_frame = None

    if not ret_rgb:
        return None, None, (rgb_ts, depth_ts)

    return color_frame, depth_frame, (rgb_ts, depth_ts)


def stop_capture_system(rgb_cap, depth_process, depth_reader):
    """Clean shutdown of both streams."""
    depth_reader.stop()
    depth_reader.join(timeout=1.0)

    rgb_cap.release()

    try:
        depth_process.terminate()
        depth_process.wait(timeout=2.0)
    except subprocess.TimeoutExpired:
        depth_process.kill()
        depth_process.wait()

    print("✓ Capture system shut down")


def test_capture_loop(depth_wrapper_path: str, duration: int = 30):
    """
    30-second test of concurrent RGB+depth capture.
    Prints frame counts, FPS, latency, and timing stats.

    Args:
        depth_wrapper_path: path to depth wrapper executable
        duration: test duration in seconds (default 30)
    """
    print(f"\n{'='*70}")
    print(f"Starting {duration}-second concurrent capture test...")
    print(f"{'='*70}\n")

    try:
        rgb_cap, depth_proc, depth_q, rgb_idx, depth_reader = start_capture_system(depth_wrapper_path)

        rgb_count = 0
        depth_count = 0
        skipped_depth = 0
        start_time = time.time()
        last_print = start_time

        loop_times = deque(maxlen=30)  # Track last 30 loop times for latency stats
        frame_gaps = deque(maxlen=30)  # Track RGB-to-depth delays

        while time.time() - start_time < duration:
            loop_start = time.time()

            color, depth, timestamps = capture_frame(rgb_cap, depth_q)

            if color is not None:
                rgb_count += 1

            if depth is not None:
                depth_count += 1
                # Track sync: depth should arrive shortly after RGB
                gap = (timestamps[1] - timestamps[0]) * 1000  # ms
                frame_gaps.append(gap)
            else:
                skipped_depth += 1

            loop_time = time.time() - loop_start
            loop_times.append(loop_time * 1000)  # Convert to ms

            # Print status every 5 seconds
            if time.time() - last_print > 5.0:
                elapsed = time.time() - start_time
                rgb_fps = rgb_count / elapsed if elapsed > 0 else 0
                depth_fps = depth_count / elapsed if elapsed > 0 else 0
                avg_loop_ms = (sum(loop_times) / len(loop_times)) if loop_times else 0
                max_loop_ms = max(loop_times) if loop_times else 0

                avg_gap_ms = (sum(frame_gaps) / len(frame_gaps)) if frame_gaps else 0

                print(f"[{elapsed:5.1f}s] RGB: {rgb_count:4d} ({rgb_fps:5.1f} fps) | "
                      f"Depth: {depth_count:4d} ({depth_fps:5.1f} fps) | "
                      f"Skipped: {skipped_depth:3d} | "
                      f"Loop: {avg_loop_ms:5.2f}ms (max {max_loop_ms:5.2f}ms) | "
                      f"Gap: {avg_gap_ms:6.2f}ms")

                last_print = time.time()

            # Small sleep to prevent CPU spin
            time.sleep(0.001)

        # Final stats
        total_time = time.time() - start_time
        rgb_fps = rgb_count / total_time if total_time > 0 else 0
        depth_fps = depth_count / total_time if total_time > 0 else 0

        print(f"\n{'='*70}")
        print(f"Test complete!")
        print(f"{'='*70}")
        print(f"RGB:   {rgb_count:5d} frames in {total_time:6.1f}s = {rgb_fps:6.2f} fps")
        print(f"Depth: {depth_count:5d} frames in {total_time:6.1f}s = {depth_fps:6.2f} fps")
        print(f"Skipped depth frames: {skipped_depth}")

        if frame_gaps:
            avg_gap = sum(frame_gaps) / len(frame_gaps)
            max_gap = max(frame_gaps)
            print(f"Sync gap (RGB→Depth): {avg_gap:6.2f}ms avg, {max_gap:6.2f}ms max")

        if loop_times:
            avg_loop = sum(loop_times) / len(loop_times)
            max_loop = max(loop_times)
            print(f"Loop time: {avg_loop:6.2f}ms avg, {max_loop:6.2f}ms max")

        print(f"{'='*70}\n")

        stop_capture_system(rgb_cap, depth_proc, depth_reader)

    except Exception as e:
        print(f"✗ Test failed: {e}")
        import traceback
        traceback.print_exc()


# =============================================================================
# Flask Integration Example
# =============================================================================

"""
To integrate with Flask, add this to your app initialization:

    from concurrent_capture import start_capture_system, capture_frame

    # Global state
    capture_state = {
        'rgb_cap': None,
        'depth_queue': None,
        'depth_reader': None,
        'depth_process': None
    }

    @app.before_first_request
    def init_capture():
        try:
            rgb_cap, depth_proc, depth_q, _, depth_reader = start_capture_system('./depth_wrapper')
            capture_state.update({
                'rgb_cap': rgb_cap,
                'depth_queue': depth_q,
                'depth_reader': depth_reader,
                'depth_process': depth_proc
            })
        except Exception as e:
            print(f"Failed to initialize capture: {e}")

    @app.route('/capture', methods=['GET'])
    def capture_endpoint():
        if capture_state['rgb_cap'] is None:
            return jsonify({'error': 'Capture system not initialized'}), 500

        color, depth, timestamps = capture_frame(
            capture_state['rgb_cap'],
            capture_state['depth_queue']
        )

        if color is None:
            return jsonify({'error': 'Failed to capture RGB frame'}), 500

        response = {
            'color_frame': {
                'shape': list(color.shape),
                'dtype': str(color.dtype),
                'data': color.tobytes().hex()
            },
            'depth_frame': None,
            'rgb_timestamp': timestamps[0],
            'depth_timestamp': timestamps[1]
        }

        if depth is not None:
            response['depth_frame'] = {
                'shape': list(depth.shape),
                'dtype': str(depth.dtype),
                'data': depth.tobytes().hex()
            }

        return jsonify(response)

    @app.teardown_appcontext
    def shutdown_capture(exception=None):
        from concurrent_capture import stop_capture_system
        if capture_state['rgb_cap'] is not None:
            stop_capture_system(
                capture_state['rgb_cap'],
                capture_state['depth_process'],
                capture_state['depth_reader']
            )
"""


# =============================================================================
# Flask Integration - DepthFrame wrapper and ConcurrentCapture class
# =============================================================================

@dataclass
class DepthFrame:
    """Depth frame wrapper compatible with Flask app's DepthFrame interface."""
    depth_map: np.ndarray  # uint16, values in mm
    frame_id: int
    timestamp_ms: int


class ConcurrentCapture:
    """
    High-level interface for concurrent RGB+depth capture.
    Compatible with Flask app's camera interface.
    """
    def __init__(self, depth_wrapper_path: str):
        """
        Initialize concurrent capture system.

        Args:
            depth_wrapper_path: path to compiled depth wrapper executable

        Raises:
            RuntimeError if initialization fails
        """
        self.rgb_cap = None
        self.depth_process = None
        self.depth_queue = None
        self.rgb_device_index = None
        self.depth_reader = None
        self.frame_id = 0
        self.start_time = time.time()
        self.depth_overlay_enabled = False

        # Serializes get_frames() -- Flask (threaded=True) calls this from
        # the UI's ~1/sec preview polling AND from the autonomy loop's own
        # thread concurrently, with nothing previously protecting rgb_cap
        # (cv2.VideoCapture) or depth_queue from concurrent access. This was
        # causing PAN_CENTER's re-detection to occasionally see an identical,
        # stale frame (verified: grasp_pixel_x matched to 12 decimal places
        # across two separate SCAN calls) since it fires several get_frames()
        # calls in quick succession, well within the UI's polling interval.
        # Confirmed live (July 4 2026) that this lock alone is sufficient --
        # after adding it, pixel_x genuinely shifted between pre/post-pan
        # detections and converged correctly. A split-buffer redesign
        # (separate rolling-buffer reads for the UI vs. a guaranteed-fresh
        # read for autonomy) was considered but isn't needed for now.
        self._lock = threading.Lock()

        try:
            self.rgb_cap, self.depth_process, self.depth_queue, self.rgb_device_index, self.depth_reader = \
                start_capture_system(depth_wrapper_path)
            print(f"[ConcurrentCapture] ✓ Initialization complete")
        except Exception as e:
            self.cleanup()
            raise

    def get_frames(self) -> Tuple[Optional[np.ndarray], Optional[DepthFrame]]:
        """
        Get the latest RGB and depth frames (non-blocking).

        Returns:
            (rgb_frame, depth_frame) tuple where:
            - rgb_frame: numpy array (BGR, uint8) or None
            - depth_frame: DepthFrame object or None
        """
        if self.rgb_cap is None:
            return None, None

        with self._lock:
            color, depth, timestamps = capture_frame(self.rgb_cap, self.depth_queue)

            depth_frame = None
            if depth is not None:
                elapsed_ms = int((timestamps[1] - self.start_time) * 1000)
                depth_frame = DepthFrame(
                    depth_map=depth,
                    frame_id=self.frame_id,
                    timestamp_ms=elapsed_ms
                )
                self.frame_id += 1
                logger.info(f"[get_frames] ✓ Wrapped depth in DepthFrame (ID: {self.frame_id-1}, shape: {depth_frame.depth_map.shape})")
            else:
                logger.debug(f"[get_frames] ⚠️  No depth frame to wrap")

        return color, depth_frame

    def apply_depth_overlay(self, frame, depth_frame):
        """Burn depth contour edges onto the RGB frame as white lines when
        depth_overlay_enabled is set. Operates on a copy so the shared live
        frame (used for inference) is never modified. Returns the frame to encode."""
        if not self.depth_overlay_enabled or frame is None or depth_frame is None:
            return frame

        latest_depth = depth_frame.depth_map
        frame = frame.copy()
        kernel = cv2.getStructuringElement(cv2.MORPH_RECT, (3, 3))
        depth_float = latest_depth.astype(np.float32)
        depth_filtered = cv2.bilateralFilter(depth_float, d=5, sigmaColor=50, sigmaSpace=5)
        depth_denoised = depth_filtered.astype(np.uint16)
        depth_scaled = cv2.resize(depth_denoised, (1280, 720), interpolation=cv2.INTER_LINEAR)
        valid = depth_scaled[depth_scaled > 0]
        if valid.size:
            dmin, dmax = int(valid.min()), int(valid.max())
            span = max(dmax - dmin, 1)
            depth_8u = np.clip((depth_scaled.astype(np.int32) - dmin) * 255 / span, 0, 255).astype(np.uint8)
            depth_8u[depth_scaled == 0] = 0
            dilated = cv2.dilate(depth_8u, kernel)
            eroded = cv2.erode(depth_8u, kernel)
            edges = (cv2.subtract(dilated, eroded) > 15).astype(np.uint8) * 255
            edges[:20, :] = 0; edges[-20:, :] = 0; edges[:, :20] = 0; edges[:, -20:] = 0
            frame[edges > 0] = [255, 255, 255]
        return frame

    def get_diagnostics(self) -> dict:
        """Return diagnostic state of depth reader thread."""
        if self.depth_reader is None:
            return {"error": "No depth reader available"}
        return self.depth_reader.get_state()

    def cleanup(self):
        """Clean shutdown of both streams."""
        if self.depth_reader is not None:
            stop_capture_system(self.rgb_cap, self.depth_process, self.depth_reader)
            self.rgb_cap = None
            self.depth_process = None
            self.depth_queue = None
            self.depth_reader = None


if __name__ == '__main__':
    import sys

    if len(sys.argv) < 2:
        print("Usage: python concurrent_capture.py <path_to_depth_wrapper>")
        print("Example: python concurrent_capture.py ./depth_wrapper")
        sys.exit(1)

    depth_wrapper = sys.argv[1]
    test_capture_loop(depth_wrapper, duration=30)
