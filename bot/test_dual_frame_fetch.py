#!/usr/bin/env python3
"""
Simple test for dual-frame fetching from Flask /capture endpoint.
Doesn't require API keys - only tests frame retrieval and decoding.
"""

import base64
import time
import sys
from pathlib import Path

import numpy as np
import requests


def decode_hex_frame(hex_str: str, dtype=np.uint8):
    """Decode hex-encoded frame data back to numpy array."""
    if not hex_str:
        return None
    try:
        frame_bytes = bytes.fromhex(hex_str)
        frame_array = np.frombuffer(frame_bytes, dtype=dtype)
        return frame_array
    except Exception as e:
        print(f"Error decoding frame: {e}")
        return None


def fetch_and_decode_frames(flask_url: str = "http://localhost:5000"):
    """Fetch frames from Flask /capture endpoint and decode them."""
    capture_endpoint = f"{flask_url}/api/capture"

    print(f"Connecting to: {capture_endpoint}")

    try:
        response = requests.get(capture_endpoint, timeout=5)
        response.raise_for_status()
    except requests.exceptions.RequestException as e:
        print(f"✗ Failed to fetch from {capture_endpoint}: {e}")
        return None, None

    try:
        data = response.json()
    except ValueError as e:
        print(f"✗ Invalid JSON response: {e}")
        return None, None

    # Decode RGB frame
    rgb_frame = None
    if data.get("color_frame"):
        rgb_hex = data["color_frame"].get("data")
        rgb_shape_list = data["color_frame"].get("shape")

        if rgb_hex and rgb_shape_list:
            rgb_array = decode_hex_frame(rgb_hex, dtype=np.uint8)
            if rgb_array is not None:
                try:
                    rgb_shape = tuple(rgb_shape_list)
                    rgb_frame = rgb_array.reshape(rgb_shape)
                except ValueError as e:
                    print(f"✗ Error reshaping RGB frame: {e}")

    # Decode depth frame
    depth_frame = None
    if data.get("depth_frame"):
        depth_hex = data["depth_frame"].get("data")
        depth_shape_list = data["depth_frame"].get("shape")

        if depth_hex and depth_shape_list:
            depth_array = decode_hex_frame(depth_hex, dtype=np.uint16)
            if depth_array is not None:
                try:
                    depth_shape = tuple(depth_shape_list)
                    depth_frame = depth_array.reshape(depth_shape)
                except ValueError as e:
                    print(f"✗ Error reshaping depth frame: {e}")

    return rgb_frame, depth_frame


def test_capture(flask_url: str = "http://localhost:5000", num_captures: int = 3):
    """Test fetching and decoding N frames."""
    print("=" * 70)
    print("Dual-Frame Capture Test (No API Keys Required)")
    print("=" * 70)
    print(f"Flask URL: {flask_url}\n")

    # Verify Flask is reachable
    try:
        response = requests.get(flask_url, timeout=2)
        print(f"✓ Flask app is reachable (status {response.status_code})\n")
    except Exception as e:
        print(f"✗ Cannot reach Flask app at {flask_url}: {e}")
        return False

    results = []

    for i in range(num_captures):
        print(f"[Frame {i + 1}/{num_captures}] Fetching...")

        try:
            rgb_frame, depth_frame = fetch_and_decode_frames(flask_url)

            if rgb_frame is not None:
                rgb_shape = rgb_frame.shape
                rgb_dtype = rgb_frame.dtype
                print(f"  ✓ RGB:   shape={rgb_shape}, dtype={rgb_dtype}")
            else:
                print(f"  ✗ RGB:   Failed to decode")
                rgb_shape = None

            if depth_frame is not None:
                depth_shape = depth_frame.shape
                depth_dtype = depth_frame.dtype
                print(f"  ✓ Depth: shape={depth_shape}, dtype={depth_dtype}")
            else:
                print(f"  ⚠️  Depth: Not available or failed to decode")
                depth_shape = None

            results.append((rgb_shape, depth_shape))

        except Exception as e:
            print(f"  ✗ Error: {e}")
            results.append((None, None))
            continue

        if i < num_captures - 1:
            time.sleep(0.2)

    # Summary
    print("\n" + "=" * 70)
    print("Results Summary:")
    print("=" * 70)

    valid_captures = [r for r in results if r[0] is not None]

    if not valid_captures:
        print("✗ No valid captures - check Flask app is running and /capture endpoint works")
        return False

    print(f"✓ Successfully captured {len(valid_captures)}/{len(results)} frames")

    # Check shape consistency
    rgb_shapes = [r[0] for r in results if r[0]]
    depth_shapes = [r[1] for r in results if r[1]]

    if rgb_shapes:
        unique_rgb = set(str(s) for s in rgb_shapes)
        if len(unique_rgb) == 1:
            print(f"✓ RGB shapes consistent: {rgb_shapes[0]}")
        else:
            print(f"⚠️  RGB shapes vary: {unique_rgb}")

    if depth_shapes:
        unique_depth = set(str(s) for s in depth_shapes)
        if len(unique_depth) == 1:
            print(f"✓ Depth shapes consistent: {depth_shapes[0]}")
        else:
            print(f"⚠️  Depth shapes vary: {unique_depth}")
    else:
        print("⚠️  No depth frames captured")

    # Verify frame properties
    if rgb_shapes and rgb_shapes[0]:
        h, w, c = rgb_shapes[0]
        expected_size = h * w * c

        if expected_size > 0:
            print(f"\n✓ Frame validation:")
            print(f"  RGB:   {h}x{w}x{c} = {expected_size:,} pixels")

    if depth_shapes and depth_shapes[0]:
        h, w = depth_shapes[0]
        expected_size = h * w
        print(f"  Depth: {h}x{w} = {expected_size:,} pixels (uint16)")

    print("=" * 70)
    return len(valid_captures) == num_captures


if __name__ == "__main__":
    flask_url = "http://localhost:5000" if len(sys.argv) < 2 else sys.argv[1]
    num_captures = 3 if len(sys.argv) < 3 else int(sys.argv[2])

    success = test_capture(flask_url, num_captures)
    sys.exit(0 if success else 1)
