#!/usr/bin/env python3
"""
Test script for depth-only wrapper fix.
Run on Jetson after recompiling with rebuild_depth_only.sh

Tests:
1. Binary compiles and outputs correct format
2. Python reader can parse frames without desync
3. DepthCamera class works with new wrapper
"""

import subprocess
import struct
import sys
import time
from pathlib import Path

def test_wrapper_output():
    """Test 1: Does wrapper output correct binary format?"""
    print("=" * 70)
    print("TEST 1: Wrapper binary format")
    print("=" * 70)

    wrapper = Path.home() / "porch-patrol" / "depth_wrapper"
    if not wrapper.exists():
        print("❌ Wrapper not found at", wrapper)
        return False

    # Set library path
    import os
    sdk_path = None
    for p in [
        Path.home() / "OrbbecSDK/lib/arm64",
        Path.home() / "Downloads/OrbbecSDK_v1.10.35/SDK/lib/arm64",
    ]:
        if p.exists():
            sdk_path = p
            break

    if not sdk_path:
        print("❌ OrbbecSDK not found")
        return False

    os.environ["LD_LIBRARY_PATH"] = str(sdk_path) + ":" + os.environ.get("LD_LIBRARY_PATH", "")

    try:
        proc = subprocess.Popen(
            [str(wrapper)],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            bufsize=0,
        )

        # Read first frame header (24 bytes: marker + stream_type + width + height + size + crc32)
        raw = proc.stdout.read(24)

        proc.terminate()
        proc.wait(timeout=2)

        if len(raw) < 24:
            print(f"❌ Got only {len(raw)} bytes, expected 24")
            return False

        marker, stream_type, width, height, size, crc32 = struct.unpack("<IIIIII", raw)

        print(f"Marker:      0x{marker:08x} (expected 0xdeadbeef)")
        print(f"Stream type: {stream_type} (0=depth)")
        print(f"Width:       {width} (expected 160)")
        print(f"Height:      {height} (expected 120)")
        print(f"Size:        {size} (expected 38400 = 160*120*2)")
        print(f"CRC32:       0x{crc32:08x}")

        if marker != 0xdeadbeef:
            print("❌ FAIL: Invalid marker")
            return False

        if stream_type != 0:
            print("❌ FAIL: Expected depth stream (type 0)")
            return False

        if width != 160 or height != 120:
            print(f"⚠️  WARNING: Unexpected dimensions {width}x{height}")

        if size != 160 * 120 * 2:
            print(f"❌ FAIL: Invalid size {size}, expected {160*120*2}")
            return False

        print("✅ PASS: Binary format correct")
        return True

    except Exception as e:
        print(f"❌ Error: {e}")
        return False

def test_python_reader():
    """Test 2: Does Python reader sync correctly?"""
    print()
    print("=" * 70)
    print("TEST 2: Python reader synchronization")
    print("=" * 70)

    wrapper = Path.home() / "porch-patrol" / "depth_wrapper"
    sdk_path = None
    for p in [
        Path.home() / "OrbbecSDK/lib/arm64",
        Path.home() / "Downloads/OrbbecSDK_v1.10.35/SDK/lib/arm64",
    ]:
        if p.exists():
            sdk_path = p
            break

    if not sdk_path:
        print("❌ OrbbecSDK not found")
        return False

    import os
    os.environ["LD_LIBRARY_PATH"] = str(sdk_path) + ":" + os.environ.get("LD_LIBRARY_PATH", "")

    try:
        proc = subprocess.Popen(
            [str(wrapper)],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            bufsize=0,
        )

        FRAME_MARKER = 0xDEADBEEF
        frames_read = 0

        # Try to read 5 frames
        for frame_num in range(5):
            # Read marker
            marker_bytes = proc.stdout.read(4)
            if len(marker_bytes) < 4:
                print(f"❌ Frame {frame_num}: Failed to read marker")
                break

            marker = struct.unpack("<I", marker_bytes)[0]
            if marker != FRAME_MARKER:
                print(f"❌ Frame {frame_num}: Invalid marker 0x{marker:08x}")
                break

            # Read header
            header = proc.stdout.read(20)
            if len(header) < 20:
                print(f"❌ Frame {frame_num}: Failed to read header")
                break

            stream_type, width, height, size, crc32 = struct.unpack("<IIIII", header)

            # Check for the critical desync indicator
            if stream_type == FRAME_MARKER:
                print(f"❌ Frame {frame_num}: DESYNC! Marker appeared as stream_type")
                break

            if width < 40 or height < 40 or width > 2048 or height > 2048:
                print(f"❌ Frame {frame_num}: Invalid dimensions {width}x{height}")
                break

            # Read frame data
            data = proc.stdout.read(size)
            if len(data) != size:
                print(f"❌ Frame {frame_num}: Failed to read frame data ({len(data)}/{size})")
                break

            # Read end marker
            end_marker_bytes = proc.stdout.read(4)
            if len(end_marker_bytes) < 4:
                print(f"❌ Frame {frame_num}: Failed to read end marker")
                break

            end_marker = struct.unpack("<I", end_marker_bytes)[0]
            if end_marker != FRAME_MARKER:
                print(f"❌ Frame {frame_num}: Invalid end marker 0x{end_marker:08x}")
                break

            frames_read += 1
            print(f"✅ Frame {frame_num}: {width}x{height}, {size} bytes")

        proc.terminate()
        proc.wait(timeout=2)

        if frames_read >= 3:
            print(f"✅ PASS: Read {frames_read} frames without desync")
            return True
        else:
            print(f"❌ FAIL: Only read {frames_read} frames")
            return False

    except Exception as e:
        print(f"❌ Error: {e}")
        import traceback
        traceback.print_exc()
        return False

def test_depth_camera_class():
    """Test 3: Does DepthCamera class work?"""
    print()
    print("=" * 70)
    print("TEST 3: DepthCamera class")
    print("=" * 70)

    try:
        sys.path.insert(0, str(Path.home() / "porch-patrol"))
        from bot.depth_camera_orbbecsdk import DepthCamera

        print("Creating DepthCamera instance...")
        cam = DepthCamera()

        if cam._backend is None:
            print("⚠️  Camera created but backend is None (wrapper not found)")
            return False

        print("Waiting for first depth frame...")
        start = time.time()
        max_wait = 10  # seconds

        while time.time() - start < max_wait:
            try:
                frame = cam._depth_frame_queue.get(timeout=1)
                if frame:
                    h, w = frame.depth_map.shape
                    depth_min = frame.depth_map.min()
                    depth_max = frame.depth_map.max()
                    print(f"✅ Got depth frame: {w}x{h}, range {depth_min}-{depth_max} mm")
                    print("✅ PASS: DepthCamera working")
                    return True
            except:
                pass

        print("❌ FAIL: No frame received within 10 seconds")
        return False

    except Exception as e:
        print(f"❌ Error: {e}")
        import traceback
        traceback.print_exc()
        return False

if __name__ == "__main__":
    results = []

    results.append(("Wrapper binary format", test_wrapper_output()))
    results.append(("Python reader sync", test_python_reader()))
    results.append(("DepthCamera class", test_depth_camera_class()))

    print()
    print("=" * 70)
    print("SUMMARY")
    print("=" * 70)
    for name, passed in results:
        status = "✅ PASS" if passed else "❌ FAIL"
        print(f"{status}: {name}")

    all_passed = all(r[1] for r in results)
    print()
    if all_passed:
        print("🎉 All tests passed!")
        sys.exit(0)
    else:
        print("❌ Some tests failed")
        sys.exit(1)
