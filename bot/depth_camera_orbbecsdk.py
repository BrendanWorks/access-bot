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
import time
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

    depth_map: np.ndarray  # uint16, values in mm
    frame_id: int
    timestamp_ms: int


@dataclass
class RGBFrame:
    """RGB frame data from Astra Pro."""

    rgb_image: np.ndarray  # uint8, shape (H, W, 3) in BGR format
    frame_id: int
    timestamp_ms: int


class DepthCamera:
    """Astra Pro depth camera via OrbbecSDK C++ wrapper."""

    def __init__(self):
        """Initialize depth and RGB camera via subprocess wrapper."""
        self._backend = None
        self._process = None
        self._depth_frame_queue = queue_module.Queue(maxsize=2)
        self._rgb_frame_queue = queue_module.Queue(maxsize=2)
        self._reader_thread = None
        self._stderr_thread = None
        self._depth_frame_count = 0
        self._rgb_frame_count = 0
        self._running = False

        try:
            # Check if wrapper exists
            if not WRAPPER_PATH.exists():
                logger.warning(f"⚠️  Depth wrapper not found at {WRAPPER_PATH}")
                self._backend = None
                return

            logger.info(f"🔄 Starting depth wrapper from {WRAPPER_PATH}")

            # Start the wrapper process with OrbbecSDK library path
            import os
            env = os.environ.copy()
            orbbec_lib = Path.home() / "OrbbecSDK" / "lib" / "arm64"
            if orbbec_lib.exists():
                env["LD_LIBRARY_PATH"] = f"{orbbec_lib}:{env.get('LD_LIBRARY_PATH', '')}"

            self._process = subprocess.Popen(
                [str(WRAPPER_PATH)],
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                bufsize=0,  # Unbuffered
                env=env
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

            # Try to read first depth frame to verify it works
            try:
                first_depth = self._depth_frame_queue.get(timeout=10)
                if first_depth:
                    logger.info(
                        f"✓ Depth camera initialized: {first_depth.depth_map.shape}, "
                        f"range {first_depth.depth_map.min()}-{first_depth.depth_map.max()}mm"
                    )
                    self._backend = "orbbecsdk_wrapper"
                    # Put frame back for next capture
                    self._depth_frame_queue.put(first_depth)
            except queue_module.Empty:
                logger.warning("⚠️  No depth frames received from wrapper (timeout)")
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
            [FRAME_MARKER:4][STREAM_TYPE:4][WIDTH:4][HEIGHT:4][SIZE:4][CRC32:4][DATA:SIZE][FRAME_MARKER:4]
            All integers are little-endian uint32
            STREAM_TYPE: 0 = DEPTH (uint16), 1 = RGB (uint8 x 3 channels)
        """
        FRAME_MARKER = 0xDEADBEEF
        FRAME_MARKER_BYTES = struct.pack("<I", FRAME_MARKER)
        STREAM_TYPE_DEPTH = 0
        STREAM_TYPE_RGB = 1
        frames_read = 0
        consecutive_errors = 0
        MAX_CONSECUTIVE_ERRORS = 10
        SEARCH_LIMIT = 1000  # Timeout faster on desync instead of searching forever

        try:
            while self._running and self._process and self._process.poll() is None:
                try:
                    # Read frame marker (4 bytes) - use as synchronization point
                    marker_bytes = self._process.stdout.read(4)
                    if len(marker_bytes) < 4:
                        process_alive = self._process.poll() is None if self._process else False
                        logger.warning(f"⚠️  Marker read failed at frame {frames_read}: got {len(marker_bytes)} bytes, expected 4 (process alive: {process_alive})")
                        break

                    marker = struct.unpack("<I", marker_bytes)[0]
                    if marker != FRAME_MARKER:
                        consecutive_errors += 1
                        logger.warning(f"⚠️  Invalid frame marker at frame {frames_read} (error #{consecutive_errors}): 0x{marker:08x}, expected 0x{FRAME_MARKER:08x}")

                        if consecutive_errors > MAX_CONSECUTIVE_ERRORS:
                            logger.error(f"❌ Too many frame sync errors ({consecutive_errors}), stopping reader thread")
                            break

                        # Try to resynchronize by searching for next marker byte-by-byte
                        logger.info("🔄 Attempting byte-by-byte resynchronization...")
                        sync_found = False
                        for search_attempt in range(SEARCH_LIMIT):
                            # Shift bytes and read one more
                            marker_bytes = marker_bytes[1:] + self._process.stdout.read(1)
                            if len(marker_bytes) < 4:
                                logger.warning("❌ EOF while searching for frame marker")
                                raise RuntimeError("Lost sync, cannot find next frame marker")

                            marker = struct.unpack("<I", marker_bytes[:4])[0]
                            if marker == FRAME_MARKER:
                                logger.info(f"✓ Resync successful at search attempt {search_attempt+1}")
                                sync_found = True
                                consecutive_errors = 0
                                break

                        if not sync_found:
                            logger.error(f"❌ Could not resynchronize after {SEARCH_LIMIT} bytes")
                            break
                        # Continue to header reading with synchronized marker_bytes
                    else:
                        consecutive_errors = 0

                    # Read header: stream_type (4) + width (4) + height (4) + size (4) + crc32 (4)
                    header = self._process.stdout.read(20)
                    if len(header) < 20:
                        logger.warning(f"⚠️  Header read failed: got {len(header)} bytes, expected 20")
                        consecutive_errors += 1
                        if consecutive_errors > MAX_CONSECUTIVE_ERRORS:
                            logger.error(f"❌ Too many frame sync errors ({consecutive_errors}), stopping")
                            break
                        # Try to resync by searching for next marker
                        logger.info(f"🔄 Attempting resynchronization (error #{consecutive_errors})...")
                        marker_bytes = header
                        while len(marker_bytes) < 4:
                            b = self._process.stdout.read(1)
                            if not b:
                                raise RuntimeError("EOF")
                            marker_bytes = marker_bytes + b
                        if struct.unpack("<I", marker_bytes[:4])[0] == FRAME_MARKER:
                            consecutive_errors = 0
                            continue
                        # Search for next marker
                        found_sync = False
                        for search_attempt in range(SEARCH_LIMIT):
                            marker_bytes = marker_bytes[1:] + self._process.stdout.read(1)
                            if struct.unpack("<I", marker_bytes[:4])[0] == FRAME_MARKER:
                                consecutive_errors = 0
                                found_sync = True
                                break
                        if not found_sync:
                            logger.error(f"❌ Could not resync after {SEARCH_LIMIT} bytes")
                            break
                        continue

                    stream_type, width, height, data_size, crc32_received = struct.unpack("<IIIII", header)

                    # CRITICAL FIX: If stream_type is 0xDEADBEEF (the marker), we're desync'd!
                    # This happens when the wrapper skipped frames and we read the next marker as stream_type.
                    # We need to treat stream_type as a marker and search forward.
                    if stream_type == FRAME_MARKER:
                        consecutive_errors += 1
                        logger.warning(f"⚠️  Desync detected! Read marker 0x{FRAME_MARKER:08x} as stream_type (error #{consecutive_errors})")
                        logger.info("🔄 Marker found mid-header, resyncing from this point...")

                        # Reconstruct marker_bytes from the stream_type field we just read
                        marker_bytes = struct.pack("<I", stream_type)
                        if struct.unpack("<I", marker_bytes)[0] == FRAME_MARKER:
                            consecutive_errors = 0
                            logger.info("✓ Resync successful, continuing frame read...")
                            continue

                        if consecutive_errors > MAX_CONSECUTIVE_ERRORS:
                            logger.error(f"❌ Desync persisting ({consecutive_errors} times), stopping")
                            break
                        continue

                    # Strict sanity check on dimensions to catch false marker syncs
                    # Expected: Astra Pro is 160x120
                    # Reject anything outside 40-2048 range (catches garbage headers)
                    if width < 40 or height < 40 or width > 2048 or height > 2048:
                        consecutive_errors += 1
                        logger.warning(f"⚠️  Invalid dimensions: {width}x{height} stream_type={stream_type} (error #{consecutive_errors}), likely false sync")

                        if consecutive_errors > MAX_CONSECUTIVE_ERRORS:
                            logger.error(f"❌ Too many frame sync errors ({consecutive_errors}), stream is unrecoverable - stopping reader thread")
                            break

                        # Stream is likely corrupt with repeated false positives, restart the wrapper
                        if consecutive_errors >= 5:
                            logger.error(f"❌ Multiple consecutive false syncs detected ({consecutive_errors}), stream unrecoverable")
                            break

                        # Try one more resync by reading fresh marker
                        logger.info("🔄 Treating invalid dimensions as false sync, restarting frame read...")
                        marker_bytes = b""
                        continue

                    # Validate expected data size based on stream type
                    if stream_type == STREAM_TYPE_DEPTH:
                        expected_data_size = width * height * 2  # uint16 per pixel
                    elif stream_type == STREAM_TYPE_RGB:
                        expected_data_size = width * height * 3  # 3 bytes per pixel (RGB888)
                    else:
                        logger.warning(f"⚠️  Unknown stream type: {stream_type}")
                        continue

                    if data_size != expected_data_size:
                        logger.warning(f"⚠️  Size mismatch: header says {data_size}, expected {expected_data_size} for {width}x{height} stream_type={stream_type}")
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
                        consecutive_errors += 1

                        if consecutive_errors > MAX_CONSECUTIVE_ERRORS:
                            logger.error(f"❌ Too many frame sync errors ({consecutive_errors}), stopping reader thread")
                            break

                        # Search for next marker
                        logger.info(f"🔄 Attempting resynchronization (error #{consecutive_errors})...")
                        marker_bytes = end_marker_bytes
                        while len(marker_bytes) < 4:
                            byte = self._process.stdout.read(1)
                            if not byte:
                                logger.warning("❌ EOF while attempting resync")
                                raise RuntimeError("Lost sync, EOF reached")
                            marker_bytes = marker_bytes + byte

                        potential_marker = struct.unpack("<I", marker_bytes[:4])[0]
                        if potential_marker == FRAME_MARKER:
                            logger.info("✓ Resync found marker immediately")
                            consecutive_errors = 0
                            continue

                        # Search byte-by-byte
                        sync_found = False
                        for search_attempt in range(SEARCH_LIMIT):
                            marker_bytes = marker_bytes[1:] + self._process.stdout.read(1)
                            if len(marker_bytes) < 4:
                                logger.warning("❌ EOF while searching")
                                raise RuntimeError("Lost sync, EOF reached")

                            marker = struct.unpack("<I", marker_bytes[:4])[0]
                            if marker == FRAME_MARKER:
                                logger.info(f"✓ Resync successful at byte {search_attempt}")
                                sync_found = True
                                consecutive_errors = 0
                                break

                        if not sync_found:
                            logger.error(f"❌ Could not resynchronize after {SEARCH_LIMIT} bytes")
                            break

                        continue

                    end_marker = struct.unpack("<I", end_marker_bytes)[0]
                    if end_marker != FRAME_MARKER:
                        consecutive_errors += 1
                        logger.warning(f"⚠️  Invalid end marker: 0x{end_marker:08x}, expected 0x{FRAME_MARKER:08x} (error #{consecutive_errors})")

                        if consecutive_errors > MAX_CONSECUTIVE_ERRORS:
                            logger.error(f"❌ Too many frame sync errors ({consecutive_errors}), stopping reader thread")
                            break

                        # Treat as marker bytes and search from here
                        logger.info(f"🔄 Attempting resynchronization (error #{consecutive_errors})...")
                        marker_bytes = end_marker_bytes
                        potential_marker = struct.unpack("<I", marker_bytes)[0]
                        if potential_marker == FRAME_MARKER:
                            logger.info("✓ Resync found marker immediately")
                            consecutive_errors = 0
                            continue

                        # Search byte-by-byte
                        sync_found = False
                        for search_attempt in range(SEARCH_LIMIT):
                            marker_bytes = marker_bytes[1:] + self._process.stdout.read(1)
                            if len(marker_bytes) < 4:
                                logger.warning("❌ EOF while searching")
                                raise RuntimeError("Lost sync, EOF reached")

                            marker = struct.unpack("<I", marker_bytes[:4])[0]
                            if marker == FRAME_MARKER:
                                logger.info(f"✓ Resync successful at byte {search_attempt}")
                                sync_found = True
                                consecutive_errors = 0
                                break

                        if not sync_found:
                            logger.error(f"❌ Could not resynchronize after {SEARCH_LIMIT} bytes")
                            break

                        continue
                    else:
                        consecutive_errors = 0

                    # Convert to numpy array and create appropriate frame based on stream type
                    frames_read += 1

                    if stream_type == STREAM_TYPE_DEPTH:
                        # Depth: uint16 array
                        depth_array = np.frombuffer(data, dtype=np.uint16).reshape(height, width)
                        self._depth_frame_count += 1
                        frame = DepthFrame(
                            depth_map=depth_array.copy(),
                            frame_id=self._depth_frame_count,
                            timestamp_ms=0,
                        )
                        logger.debug(f"✓ Depth Frame {self._depth_frame_count}: valid CRC32, {width}x{height}")

                        # Put in depth queue (drop oldest if full)
                        try:
                            self._depth_frame_queue.put_nowait(frame)
                        except queue_module.Full:
                            try:
                                self._depth_frame_queue.get_nowait()  # Drop oldest
                                self._depth_frame_queue.put_nowait(frame)
                            except:
                                pass

                    elif stream_type == STREAM_TYPE_RGB:
                        # RGB: uint8 array (3 channels) - convert from RGB to BGR for OpenCV
                        rgb_array = np.frombuffer(data, dtype=np.uint8).reshape(height, width, 3)
                        # OpenCV uses BGR format, SDK provides RGB, so swap channels
                        bgr_array = rgb_array[:, :, ::-1].copy()
                        self._rgb_frame_count += 1
                        frame = RGBFrame(
                            rgb_image=bgr_array,
                            frame_id=self._rgb_frame_count,
                            timestamp_ms=0,
                        )
                        logger.debug(f"✓ RGB Frame {self._rgb_frame_count}: valid CRC32, {width}x{height}")

                        # Put in RGB queue (drop oldest if full)
                        try:
                            self._rgb_frame_queue.put_nowait(frame)
                        except queue_module.Full:
                            try:
                                self._rgb_frame_queue.get_nowait()  # Drop oldest
                                self._rgb_frame_queue.put_nowait(frame)
                            except:
                                pass

                except struct.error as e:
                    logger.error(f"❌ Struct unpack failed: {e}")
                    break
                except Exception as e:
                    logger.error(f"❌ Frame read error: {e}", exc_info=True)
                    break

        except Exception as e:
            logger.error(f"❌ Reader thread fatal error after {frames_read} frames: {e}", exc_info=True)
        finally:
            self._running = False
            logger.info(f"📡 Frame reader thread stopped (read {frames_read} frames, process alive: {self._process.poll() is None if self._process else 'N/A'})")

    def capture_depth(self) -> DepthFrame | None:
        """Capture a depth frame.

        Returns:
            DepthFrame with depth_map (numpy uint16 array) or None if unavailable
        """
        if not self._backend or not self._running:
            return None

        try:
            frame = self._depth_frame_queue.get(timeout=0.5)
            return frame
        except queue_module.Empty:
            return None

    def capture_rgb(self) -> RGBFrame | None:
        """Capture an RGB frame.

        Returns:
            RGBFrame with rgb_image (numpy uint8 BGR array) or None if unavailable
        """
        if not self._backend or not self._running:
            return None

        try:
            frame = self._rgb_frame_queue.get(timeout=0.5)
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
                try:
                    self._process.kill()
                except:
                    pass
            finally:
                self._process = None

        # Wait for reader thread to exit
        if self._reader_thread and self._reader_thread.is_alive():
            self._reader_thread.join(timeout=1)

        # Wait for stderr thread to exit
        if self._stderr_thread and self._stderr_thread.is_alive():
            self._stderr_thread.join(timeout=1)

        time.sleep(0.1)  # Small delay to ensure resources released
        logger.info("📡 Depth camera closed")

    def get_frames(self):
        """Get latest RGB and depth frames (ConcurrentCapture-compatible API).

        Returns:
            Tuple[Optional[np.ndarray], Optional[DepthFrame]]:
            - rgb_frame: numpy array (BGR, uint8) or None
            - depth_frame: DepthFrame object or None

        Compatibility wrapper for autonomy state machine which expects
        the ConcurrentCapture.get_frames() API.
        """
        rgb_frame = self.capture_rgb()
        depth_frame = self.capture_depth()

        # DIAGNOSTIC: Log queue states
        try:
            rgb_qsize = self._rgb_frame_queue.qsize()
            depth_qsize = self._depth_frame_queue.qsize()
            logger.debug(f"[get_frames] Queue sizes: RGB={rgb_qsize}, Depth={depth_qsize}")
        except:
            pass

        # Convert RGBFrame to numpy array (ConcurrentCapture returns raw numpy array)
        rgb_array = None
        if rgb_frame is not None:
            rgb_array = rgb_frame.rgb_image
            logger.debug(f"[get_frames] ✓ RGB frame: shape={rgb_array.shape}, dtype={rgb_array.dtype}")
        else:
            logger.debug(f"[get_frames] ⚠️  RGB frame is None (queue empty or not running)")

        if depth_frame is not None:
            logger.debug(f"[get_frames] ✓ Depth frame: shape={depth_frame.depth_map.shape}")
        else:
            logger.debug(f"[get_frames] ⚠️  Depth frame is None")

        return rgb_array, depth_frame
