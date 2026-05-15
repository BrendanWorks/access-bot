"""OrbbecSDK depth camera via compiled C++ wrapper subprocess.

Uses a compiled C++ binary (depth_wrapper) that reads from OrbbecSDK
and outputs binary depth frames to stdout. Python reads from the pipe.

Usage:
    from bot.depth_camera_orbbecsdk import DepthCamera, DepthFrame
    depth_cam = DepthCamera()
    frame = depth_cam.capture_depth()
    if frame:
        print(f"Depth: {frame.depth_map.shape}, range: {frame.depth_map.min()}-{frame.depth_map.max()}mm")
"""

import subprocess
import struct
import numpy as np
import logging
from pathlib import Path
from dataclasses import dataclass
import threading
import queue as queue_module
import zlib

logger = logging.getLogger(__name__)

# Path to compiled wrapper binary
# Use absolute path: check in home directory first, then current directory
WRAPPER_PATH = Path.home() / "porch-patrol" / "depth_wrapper"
if not WRAPPER_PATH.exists():
    # Fallback to current directory
    WRAPPER_PATH = Path.cwd() / "depth_wrapper"


@dataclass
class DepthFrame:
    """Depth frame data from Astra Pro."""

    depth_map: np.ndarray  # uint16 (640x480), values in mm
    frame_id: int
    timestamp_ms: int


class DepthCamera:
    """Astra Pro depth camera via OrbbecSDK C++ wrapper."""

    def __init__(self):
        """Initialize depth camera via subprocess wrapper."""
        self._backend = None
        self._process = None
        self._frame_queue = queue_module.Queue(maxsize=2)
        self._reader_thread = None
        self._stderr_thread = None
        self._frame_count = 0
        self._running = False

        try:
            # Check if wrapper exists
            if not WRAPPER_PATH.exists():
                logger.warning(f"⚠️  Depth wrapper not found at {WRAPPER_PATH}")
                self._backend = None
                return

            logger.info(f"🔄 Starting depth wrapper from {WRAPPER_PATH}")

            # Start the wrapper process
            self._process = subprocess.Popen(
                [str(WRAPPER_PATH)],
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                bufsize=0,  # Unbuffered
            )

            logger.info("✓ Depth wrapper process started")

            # Start stderr reader thread to capture any wrapper errors
            self._running = True
            self._stderr_thread = threading.Thread(target=self._stderr_loop, daemon=True)
            self._stderr_thread.start()

            # Start reader thread for frames
            self._reader_thread = threading.Thread(target=self._reader_loop, daemon=True)
            self._reader_thread.start()

            logger.info("✓ Frame reader thread started")

            # Try to read first frame to verify it works
            try:
                first_frame = self._frame_queue.get(timeout=5)
                if first_frame:
                    logger.info(
                        f"✓ Depth camera initialized: {first_frame.depth_map.shape}, "
                        f"range {first_frame.depth_map.min()}-{first_frame.depth_map.max()}mm"
                    )
                    self._backend = "orbbecsdk_wrapper"
                    # Put frame back for next capture
                    self._frame_queue.put(first_frame)
            except queue_module.Empty:
                logger.warning("⚠️  No frames received from wrapper (timeout)")
                # Check if process crashed
                poll_result = self._process.poll() if self._process else None
                if poll_result is not None:
                    logger.error(f"❌ Wrapper process exited with code {poll_result}")
                self.close()
                self._backend = None

        except Exception as e:
            logger.error(f"❌ Failed to start depth wrapper: {e}")
            self.close()
            self._backend = None

    def _stderr_loop(self):
        """Background thread that reads and logs stderr from the wrapper process."""
        try:
            if not self._process or not self._process.stderr:
                return

            for line in iter(self._process.stderr.readline, b''):
                if not line:
                    break
                try:
                    error_msg = line.decode('utf-8', errors='replace').strip()
                    logger.error(f"[wrapper stderr] {error_msg}")
                except Exception as e:
                    logger.error(f"[wrapper stderr decode error] {e}")
        except Exception as e:
            logger.error(f"❌ Stderr reader thread error: {e}")
        finally:
            logger.info("📡 Stderr reader thread stopped")

    def _reader_loop(self):
        """Background thread that reads frames from the wrapper process.

        Frame format (robust with synchronization):
            [FRAME_MARKER:4][WIDTH:4][HEIGHT:4][SIZE:4][CRC32:4][DATA:SIZE][FRAME_MARKER:4]
            All integers are little-endian uint32
        """
        FRAME_MARKER = 0xDEADBEEF
        try:
            while self._running and self._process and self._process.poll() is None:
                try:
                    # Read frame marker (4 bytes) - use as synchronization point
                    marker_bytes = self._process.stdout.read(4)
                    if len(marker_bytes) < 4:
                        logger.warning(f"⚠️  Marker read failed: got {len(marker_bytes)} bytes, expected 4")
                        break

                    marker = struct.unpack("<I", marker_bytes)[0]
                    if marker != FRAME_MARKER:
                        logger.warning(f"⚠️  Invalid frame marker: 0x{marker:08x}, expected 0x{FRAME_MARKER:08x}")
                        # Try to resynchronize by searching for next marker
                        logger.info("🔄 Attempting to resynchronize...")
                        continue

                    # Read header: width (4) + height (4) + size (4) + crc32 (4)
                    header = self._process.stdout.read(16)
                    if len(header) < 16:
                        logger.warning(f"⚠️  Header read failed: got {len(header)} bytes, expected 16")
                        break

                    width, height, data_size, crc32_received = struct.unpack("<IIII", header)

                    # Sanity check on dimensions
                    if width == 0 or height == 0 or width > 10000 or height > 10000:
                        logger.warning(f"⚠️  Invalid dimensions: {width}x{height}, skipping frame")
                        continue

                    expected_data_size = width * height * 2
                    if data_size != expected_data_size:
                        logger.warning(f"⚠️  Size mismatch: header says {data_size}, expected {expected_data_size} for {width}x{height}")
                        # Skip this frame and try to resynchronize
                        logger.info("🔄 Attempting to resynchronize...")
                        continue

                    logger.debug(f"📊 Frame: {width}x{height}, size={data_size}, crc32=0x{crc32_received:08x}")

                    # Read depth data in chunks (to avoid MemoryError on Jetson)
                    data = b""
                    chunk_size = 65536  # 64KB chunks
                    remaining = data_size

                    while remaining > 0:
                        to_read = min(chunk_size, remaining)
                        chunk = self._process.stdout.read(to_read)
                        if not chunk:
                            logger.warning(f"⚠️  Data read failed: got {len(data)} bytes, expected {data_size}")
                            raise RuntimeError("Unexpected EOF reading depth data")
                        data += chunk
                        remaining -= len(chunk)

                    if len(data) != data_size:
                        logger.warning(f"⚠️  Data read failed: got {len(data)} bytes, expected {data_size}")
                        break

                    # Verify CRC32
                    crc32_calculated = zlib.crc32(data) & 0xffffffff
                    if crc32_calculated != crc32_received:
                        logger.warning(
                            f"⚠️  CRC32 mismatch: calculated 0x{crc32_calculated:08x}, "
                            f"received 0x{crc32_received:08x} - frame corrupted, skipping"
                        )
                        continue

                    # Read end marker (4 bytes)
                    end_marker_bytes = self._process.stdout.read(4)
                    if len(end_marker_bytes) < 4:
                        logger.warning(f"⚠️  End marker read failed: got {len(end_marker_bytes)} bytes, expected 4")
                        break

                    end_marker = struct.unpack("<I", end_marker_bytes)[0]
                    if end_marker != FRAME_MARKER:
                        logger.warning(f"⚠️  Invalid end marker: 0x{end_marker:08x}, expected 0x{FRAME_MARKER:08x}")
                        continue

                    # Convert to numpy array
                    depth_array = np.frombuffer(data, dtype=np.uint16).reshape(height, width)

                    # Create frame
                    self._frame_count += 1
                    frame = DepthFrame(
                        depth_map=depth_array.copy(),
                        frame_id=self._frame_count,
                        timestamp_ms=0,
                    )

                    logger.debug(f"✓ Frame {self._frame_count}: valid CRC32, {width}x{height}")

                    # Put in queue (drop oldest if full)
                    try:
                        self._frame_queue.put_nowait(frame)
                    except queue_module.Full:
                        try:
                            self._frame_queue.get_nowait()  # Drop oldest
                            self._frame_queue.put_nowait(frame)
                        except:
                            pass

                except struct.error as e:
                    logger.error(f"❌ Struct unpack failed: {e}")
                    break
                except Exception as e:
                    logger.error(f"❌ Frame read error: {e}", exc_info=True)
                    break

        except Exception as e:
            logger.error(f"❌ Reader thread fatal error: {e}", exc_info=True)
        finally:
            self._running = False
            logger.info("📡 Frame reader thread stopped")

    def capture_depth(self) -> DepthFrame | None:
        """Capture a depth frame.

        Returns:
            DepthFrame with depth_map (numpy uint16 array) or None if unavailable
        """
        if not self._backend or not self._running:
            return None

        try:
            frame = self._frame_queue.get(timeout=0.5)
            return frame
        except queue_module.Empty:
            return None

    def close(self):
        """Clean up resources."""
        self._running = False

        if self._process:
            try:
                self._process.terminate()
                self._process.wait(timeout=2)
            except:
                self._process.kill()
            self._process = None

        logger.info("📡 Depth camera closed")
