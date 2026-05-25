#!/usr/bin/env python3
"""
Depth-only diagnostic test. Tests the depth subprocess directly without requiring RGB camera.
This isolates the depth reader from RGB complications.
"""

import subprocess
import struct
import threading
import queue
import numpy as np
import time
import logging
import select
import sys
from typing import Optional

# Set up logging to both file and console
logging.basicConfig(
    level=logging.DEBUG,
    format='%(asctime)s - %(levelname)s - %(message)s',
    handlers=[
        logging.FileHandler('/tmp/depth_only_diagnosis.log'),
        logging.StreamHandler()
    ]
)
logger = logging.getLogger(__name__)

# Constants from concurrent_capture.py
MARKER = b'\xEF\xBE\xAD\xDE'  # 0xDEADBEEF in little-endian
MARKER_LEN = len(MARKER)
FRAME_HEADER_SIZE = 20  # stream_type, width, height, data_size, crc32 (5 x uint32)

def get_next_depth_frame(stream, timeout=1.0) -> Optional[np.ndarray]:
    """Read single depth frame using select() for non-blocking I/O."""
    try:
        fd = stream.fileno()
        start_time = time.time()
        bytes_scanned = 0
        window = b''

        # Find start marker
        while True:
            elapsed = time.time() - start_time
            if elapsed > timeout:
                logger.warning(f"TIMEOUT (stage: MARKER_SEARCH) after {bytes_scanned} bytes, window={window.hex() if window else 'empty'}")
                return None

            remaining = timeout - elapsed
            if remaining <= 0:
                logger.warning(f"TIMEOUT (stage: MARKER_SEARCH) before select() call")
                return None

            ready, _, _ = select.select([fd], [], [], remaining)
            if not ready:
                logger.warning(f"select() timeout (stage: MARKER_SEARCH) after {bytes_scanned} bytes")
                return None

            try:
                byte = stream.read(1)
                if not byte:
                    logger.warning(f"EOF (stage: MARKER_SEARCH) after {bytes_scanned} bytes")
                    return None
            except Exception as e:
                logger.error(f"read error (stage: MARKER_SEARCH): {e}")
                return None

            bytes_scanned += 1
            window += byte
            if len(window) > MARKER_LEN:
                window = window[-MARKER_LEN:]

            if window == MARKER:
                logger.info(f"✓ Found marker after {bytes_scanned} bytes")
                break

        # Read header
        header_data = b''
        while len(header_data) < FRAME_HEADER_SIZE:
            elapsed = time.time() - start_time
            if elapsed > timeout:
                logger.warning(f"TIMEOUT (stage: HEADER_READ) got {len(header_data)}/{FRAME_HEADER_SIZE} bytes")
                return None

            remaining = timeout - elapsed
            if remaining <= 0:
                logger.warning(f"TIMEOUT (stage: HEADER_READ) before select() call")
                return None

            ready, _, _ = select.select([fd], [], [], remaining)
            if not ready:
                logger.warning(f"select() timeout (stage: HEADER_READ) got {len(header_data)}/{FRAME_HEADER_SIZE} bytes")
                return None

            chunk = stream.read(FRAME_HEADER_SIZE - len(header_data))
            if not chunk:
                logger.warning(f"EOF (stage: HEADER_READ) got {len(header_data)}/{FRAME_HEADER_SIZE} bytes")
                return None
            header_data += chunk

        stream_type, width, height, data_size, crc32_value = struct.unpack('<IIIII', header_data)

        if stream_type not in (0, 1) or width <= 0 or height <= 0 or data_size <= 0 or data_size > 10_000_000:
            logger.warning(f"Invalid header: stream_type={stream_type}, w={width}, h={height}, size={data_size}")
            return None

        logger.debug(f"Header: type={stream_type}, {width}x{height}, {data_size} bytes")

        # Read payload
        payload = b''
        while len(payload) < data_size:
            elapsed = time.time() - start_time
            if elapsed > timeout:
                logger.warning(f"TIMEOUT (stage: PAYLOAD_READ) got {len(payload)}/{data_size} bytes")
                return None

            remaining = timeout - elapsed
            if remaining <= 0:
                logger.warning(f"TIMEOUT (stage: PAYLOAD_READ) before select() call")
                return None

            ready, _, _ = select.select([fd], [], [], remaining)
            if not ready:
                logger.warning(f"select() timeout (stage: PAYLOAD_READ) got {len(payload)}/{data_size} bytes")
                return None

            to_read = min(data_size - len(payload), 8192)
            chunk = stream.read(to_read)
            if not chunk:
                logger.warning(f"EOF (stage: PAYLOAD_READ) got {len(payload)}/{data_size} bytes")
                return None
            payload += chunk

        # Read end marker
        end_marker = b''
        while len(end_marker) < 4:
            elapsed = time.time() - start_time
            if elapsed > timeout:
                logger.warning(f"TIMEOUT (stage: END_MARKER_READ) got {len(end_marker)}/4 bytes")
                return None

            remaining = timeout - elapsed
            if remaining <= 0:
                logger.warning(f"TIMEOUT (stage: END_MARKER_READ) before select() call")
                return None

            ready, _, _ = select.select([fd], [], [], remaining)
            if not ready:
                logger.warning(f"select() timeout (stage: END_MARKER_READ) got {len(end_marker)}/4 bytes")
                return None

            chunk = stream.read(4 - len(end_marker))
            if not chunk:
                logger.warning(f"EOF (stage: END_MARKER_READ) got {len(end_marker)}/4 bytes")
                return None
            end_marker += chunk

        if end_marker != MARKER:
            logger.warning(f"Invalid end marker: got {end_marker.hex()}, expected {MARKER.hex()}")
            return None

        frame = np.frombuffer(payload, dtype=np.uint16).reshape(height, width)
        logger.debug(f"✓ Frame complete: {height}x{width}")
        return frame

    except Exception as e:
        logger.error(f"exception: {e}")
        return None


def run_depth_only_test(depth_wrapper_path: str, duration: int = 300):
    """Test depth reader directly without RGB."""
    print(f"\n{'='*80}")
    print(f"DEPTH-ONLY STALL DIAGNOSTIC - {duration} seconds")
    print(f"{'='*80}\n")
    print(f"Logging to: /tmp/depth_only_diagnosis.log")
    print(f"Start time: {time.strftime('%Y-%m-%d %H:%M:%S')}\n")

    try:
        # Start depth wrapper
        print(f"[1/2] Starting depth wrapper subprocess...")
        depth_proc = subprocess.Popen(
            [depth_wrapper_path],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            bufsize=0  # Unbuffered
        )
        print(f"✓ Subprocess started, PID {depth_proc.pid}\n")

        # Test reading frames
        print(f"[2/2] Reading frames for {duration} seconds...\n")
        start_time = time.time()
        frame_count = 0
        error_count = 0
        timeout_count = 0
        last_status_time = start_time
        last_frame_time = start_time

        while time.time() - start_time < duration:
            now = time.time()

            # Try to read one frame
            frame = get_next_depth_frame(depth_proc.stdout, timeout=2.0)

            if frame is not None:
                frame_count += 1
                last_frame_time = now
            else:
                error_count += 1
                timeout_count += 1

            # Print status every 5 seconds
            if now - last_status_time >= 5.0:
                elapsed = now - start_time
                fps = frame_count / elapsed if elapsed > 0 else 0
                time_since_last = now - last_frame_time

                print(f"[{elapsed:6.1f}s] Frames: {frame_count:5d} | FPS: {fps:5.1f} | "
                      f"Errors: {error_count:4d} | "
                      f"Last frame: {time_since_last:5.1f}s ago | "
                      f"Subprocess: {'ALIVE' if depth_proc.poll() is None else 'DEAD'}")

                if time_since_last > 2.0:
                    print(f"        ⚠️  STALLED - no frame for {time_since_last:.1f}s!")

                last_status_time = now

            # Minimal sleep
            time.sleep(0.001)

        # Final stats
        elapsed = time.time() - start_time
        fps = frame_count / elapsed if elapsed > 0 else 0

        print(f"\n{'='*80}")
        print(f"TEST COMPLETE after {elapsed:.1f} seconds")
        print(f"{'='*80}")
        print(f"Frames read: {frame_count}")
        print(f"FPS: {fps:.1f}")
        print(f"Errors: {error_count}")
        print(f"Subprocess final state: {'ALIVE' if depth_proc.poll() is None else 'DEAD'}")
        print(f"\nCheck /tmp/depth_only_diagnosis.log for detailed diagnostics")
        print(f"Look for lines with: TIMEOUT, EOF, or select()")
        print(f"{'='*80}\n")

        # Cleanup
        depth_proc.terminate()
        depth_proc.wait(timeout=2)

    except Exception as e:
        print(f"\n✗ Test failed: {e}")
        import traceback
        traceback.print_exc()
        logger.exception("Test failed")


if __name__ == '__main__':
    if len(sys.argv) < 2:
        print("Usage: python3 test_depth_only_stall.py <path_to_depth_wrapper> [duration_seconds]")
        print("Example: python3 test_depth_only_stall.py ./depth_wrapper 300")
        sys.exit(1)

    depth_wrapper = sys.argv[1]
    duration = int(sys.argv[2]) if len(sys.argv) > 2 else 300

    run_depth_only_test(depth_wrapper, duration)
