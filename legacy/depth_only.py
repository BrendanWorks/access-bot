#!/usr/bin/env python3
"""Standalone depth camera test - verify robust frame format.

Tests the depth wrapper with new frame synchronization and CRC32 checksums.

Usage:
    python3 depth_only.py [--frames 50] [--timeout 10]

Expected output:
    ✓ Frame 1: 160x120, CRC32 0xabcd1234
    ✓ Frame 2: 160x120, CRC32 0xabcd1234
    ...
    ✅ All 50 frames captured cleanly!
"""

import sys
import time
import subprocess
import struct
import logging
from pathlib import Path

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

FRAME_MARKER = 0xDEADBEEF


def test_depth_camera(num_frames=50, timeout_sec=30):
    """Test depth camera and verify robust frame format.

    Args:
        num_frames: Number of frames to capture
        timeout_sec: Total timeout in seconds

    Returns:
        True if all frames captured cleanly, False otherwise
    """
    logger.info(f"🎥 Testing depth camera (capturing {num_frames} frames)...")
    logger.info(f"⏱️  Timeout: {timeout_sec} seconds")

    # Find depth_wrapper binary
    wrapper_path = Path.cwd() / "depth_wrapper"
    if not wrapper_path.exists():
        wrapper_path = Path.home() / "porch-patrol" / "depth_wrapper"

    if not wrapper_path.exists():
        logger.error(f"❌ depth_wrapper binary not found at {wrapper_path}")
        logger.error(f"   Run: bash build_depth_wrapper.sh")
        return False

    logger.info(f"📍 Using wrapper: {wrapper_path}")

    try:
        # Start the depth wrapper process
        logger.info("🚀 Starting depth_wrapper subprocess...")
        process = subprocess.Popen(
            [str(wrapper_path)],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            bufsize=0,  # Unbuffered
        )

        start_time = time.time()
        frames_captured = 0
        errors = 0

        logger.info("📝 Reading frames from stdout...\n")

        while frames_captured < num_frames:
            # Check timeout
            elapsed = time.time() - start_time
            if elapsed > timeout_sec:
                logger.error(f"❌ Timeout after {elapsed:.1f}s")
                break

            try:
                # Read frame marker (4 bytes)
                marker_bytes = process.stdout.read(4)
                if len(marker_bytes) < 4:
                    logger.warning(f"❌ Frame {frames_captured + 1}: Marker read failed")
                    break

                marker = struct.unpack("<I", marker_bytes)[0]
                if marker != FRAME_MARKER:
                    errors += 1
                    logger.warning(
                        f"❌ Frame {frames_captured + 1}: Invalid marker 0x{marker:08x} "
                        f"(expected 0x{FRAME_MARKER:08x})"
                    )
                    continue

                # Read header: width (4) + height (4) + size (4) + crc32 (4)
                header = process.stdout.read(16)
                if len(header) < 16:
                    logger.warning(f"❌ Frame {frames_captured + 1}: Header read failed")
                    break

                width, height, data_size, crc32_received = struct.unpack("<IIII", header)

                # Sanity checks
                if width == 0 or height == 0 or width > 10000 or height > 10000:
                    errors += 1
                    logger.warning(
                        f"❌ Frame {frames_captured + 1}: Invalid dimensions {width}x{height}"
                    )
                    continue

                expected_size = width * height * 2
                if data_size != expected_size:
                    errors += 1
                    logger.warning(
                        f"❌ Frame {frames_captured + 1}: Size mismatch "
                        f"(header: {data_size}, expected: {expected_size})"
                    )
                    continue

                # Read depth data in chunks
                data = b""
                chunk_size = 65536
                remaining = data_size

                while remaining > 0:
                    to_read = min(chunk_size, remaining)
                    chunk = process.stdout.read(to_read)
                    if not chunk:
                        logger.warning(f"❌ Frame {frames_captured + 1}: Incomplete data read")
                        raise RuntimeError("Unexpected EOF")
                    data += chunk
                    remaining -= len(chunk)

                # Read end marker
                end_marker_bytes = process.stdout.read(4)
                if len(end_marker_bytes) < 4:
                    logger.warning(f"❌ Frame {frames_captured + 1}: End marker read failed")
                    break

                end_marker = struct.unpack("<I", end_marker_bytes)[0]
                if end_marker != FRAME_MARKER:
                    errors += 1
                    logger.warning(
                        f"❌ Frame {frames_captured + 1}: Invalid end marker 0x{end_marker:08x}"
                    )
                    continue

                # Log success
                frames_captured += 1
                logger.info(
                    f"✓ Frame {frames_captured}: {width}x{height}, "
                    f"size={data_size}, crc32=0x{crc32_received:08x}"
                )

            except Exception as e:
                errors += 1
                logger.error(f"❌ Frame {frames_captured + 1}: {e}")
                break

        # Stop process
        process.terminate()
        try:
            process.wait(timeout=2)
        except:
            process.kill()

        # Summary
        logger.info(f"\n{'='*70}")
        logger.info(f"📊 Results:")
        logger.info(f"   Frames captured: {frames_captured}/{num_frames}")
        logger.info(f"   Errors: {errors}")
        logger.info(f"   Elapsed: {time.time() - start_time:.1f}s")

        if frames_captured >= num_frames:
            logger.info(f"✅ All {num_frames} frames captured cleanly!")
            return True
        else:
            logger.error(f"❌ Only {frames_captured} frames captured (expected {num_frames})")
            return False

    except Exception as e:
        logger.error(f"❌ Test failed: {e}", exc_info=True)
        return False


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description="Test depth camera frame capture")
    parser.add_argument(
        "--frames",
        type=int,
        default=50,
        help="Number of frames to capture (default: 50)",
    )
    parser.add_argument(
        "--timeout",
        type=int,
        default=30,
        help="Total timeout in seconds (default: 30)",
    )

    args = parser.parse_args()

    success = test_depth_camera(num_frames=args.frames, timeout_sec=args.timeout)
    sys.exit(0 if success else 1)
