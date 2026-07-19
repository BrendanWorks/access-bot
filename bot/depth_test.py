#!/usr/bin/env python3
"""
depth_test.py

Pulls one RGB+depth frame from the Astra Pro (via ConcurrentCapture), optionally
locates a bottle in the RGB frame via the MolmoPoint Modal endpoint, and prints
the raw depth data: array stats, the depth reading at the detected grasp pixel,
and a coverage grid across the frame.

No mocking, no fallback depths — every number printed comes straight off the
sensor or the mapping math, including zeros where the sensor has no reading.

Run this on the Jetson (needs the Astra Pro + compiled depth_wrapper):
    python3 bot/depth_test.py
"""

import os
import sys
import time
import base64

import cv2
import numpy as np

# Make the repo root importable regardless of the cwd this is invoked from.
THIS_DIR = os.path.dirname(os.path.abspath(__file__))
REPO_ROOT = os.path.dirname(THIS_DIR)
if REPO_ROOT not in sys.path:
    sys.path.insert(0, REPO_ROOT)

from concurrent_capture import ConcurrentCapture  # noqa: E402
from bot.grasp_executor import call_molmopoint  # noqa: E402

DEPTH_WRAPPER_PATH = os.path.join(REPO_ROOT, "depth_wrapper")
OBJECT_TYPE = "bottle"
GRID_SIZE = 10
FRAME_TIMEOUT_S = 15.0


def grab_pair(capture, timeout_s=FRAME_TIMEOUT_S):
    """Poll get_frames() until both an RGB frame and a depth frame have arrived,
    or time out. get_frames() is non-blocking and returns None for whichever
    stream hasn't produced a frame yet, so a single call isn't reliable."""
    deadline = time.time() + timeout_s
    rgb, depth_frame = None, None
    while time.time() < deadline:
        color, depth = capture.get_frames()
        if color is not None:
            rgb = color
        if depth is not None:
            depth_frame = depth
        if rgb is not None and depth_frame is not None:
            return rgb, depth_frame
        time.sleep(0.03)
    return rgb, depth_frame


def rgb_to_depth_pixel(x, y, rgb_w, rgb_h, depth_w, depth_h):
    """Linear mapping from RGB pixel space to depth pixel space (same formula
    control_ui.py's get_depth_at_point uses, so numbers line up with production)."""
    dx = max(0, min(int(x * depth_w / rgb_w), depth_w - 1))
    dy = max(0, min(int(y * depth_h / rgb_h), depth_h - 1))
    return dx, dy


def print_depth_stats(depth_map):
    total = depth_map.size
    zero_count = int(np.count_nonzero(depth_map == 0))
    non_zero = depth_map[depth_map > 0]

    print("\n--- Raw Depth Array Stats ---")
    print(f"shape: {depth_map.shape}  dtype: {depth_map.dtype}")
    print(f"total pixels: {total}")
    print(f"zero (invalid) pixels: {zero_count} ({100 * zero_count / total:.1f}%)")
    print(f"raw min: {int(depth_map.min())}mm  raw max: {int(depth_map.max())}mm")
    if non_zero.size:
        print(f"non-zero min: {int(non_zero.min())}mm")
        print(f"non-zero max: {int(non_zero.max())}mm")
        print(f"non-zero median: {int(np.median(non_zero))}mm")
        print(f"non-zero mean: {non_zero.mean():.1f}mm")
    else:
        print("non-zero stats: N/A (every pixel in this frame is zero)")


def print_coverage_grid(depth_map, grid_size=GRID_SIZE):
    h, w = depth_map.shape[:2]
    cell_h = max(1, h // grid_size)
    cell_w = max(1, w // grid_size)

    print(f"\n--- Depth Coverage Grid ({grid_size}x{grid_size} cells, mean mm per cell, "
          f"'zero' cells have no valid readings at all) ---")
    for row in range(grid_size):
        y0 = row * cell_h
        y1 = h if row == grid_size - 1 else (row + 1) * cell_h
        cells = []
        for col in range(grid_size):
            x0 = col * cell_w
            x1 = w if col == grid_size - 1 else (col + 1) * cell_w
            cell = depth_map[y0:y1, x0:x1]
            non_zero = cell[cell > 0]
            cells.append("zero" if non_zero.size == 0 else f"{int(non_zero.mean()):4d}")
        print(" ".join(f"{c:>4}" for c in cells))


def report_grasp_pixel_depth(depth_map, grasp_x, grasp_y, rgb_w, rgb_h):
    depth_h, depth_w = depth_map.shape[:2]
    dx, dy = rgb_to_depth_pixel(grasp_x, grasp_y, rgb_w, rgb_h, depth_w, depth_h)
    raw_value = int(depth_map[dy, dx])

    print(f"\n--- Depth at Grasp Pixel ---")
    print(f"RGB pixel: ({grasp_x:.1f}, {grasp_y:.1f})  →  depth pixel: ({dx}, {dy}) "
          f"of shape {depth_map.shape}")
    print(f"Raw single-pixel depth value: {raw_value}mm"
          + (" (INVALID/zero — sensor has no reading here)" if raw_value == 0 else ""))

    # Report the raw 5x5 neighborhood too — no median substitution, just the
    # actual readings, so you can see how sparse/dense coverage is at this point.
    y0, y1 = max(0, dy - 2), min(depth_h, dy + 3)
    x0, x1 = max(0, dx - 2), min(depth_w, dx + 3)
    neighborhood = depth_map[y0:y1, x0:x1]
    non_zero = neighborhood[neighborhood > 0]
    print(f"5x5 neighborhood around grasp pixel: {non_zero.size}/{neighborhood.size} valid readings")
    if non_zero.size:
        print(f"  raw values: {sorted(int(v) for v in non_zero.tolist())}")


def main():
    print(f"[depth_test] Initializing ConcurrentCapture ({DEPTH_WRAPPER_PATH})...")
    capture = ConcurrentCapture(DEPTH_WRAPPER_PATH)

    try:
        print("[depth_test] Pulling one frame...")
        rgb_frame, depth_frame = grab_pair(capture)

        if rgb_frame is None:
            print("[depth_test] No RGB frame received within timeout.")
        else:
            print(f"[depth_test] RGB frame: shape={rgb_frame.shape}, dtype={rgb_frame.dtype}")

        if depth_frame is None:
            print("[depth_test] No depth frame received within timeout. Nothing further to report.")
            return

        depth_map = depth_frame.depth_map
        print(f"[depth_test] Depth frame: id={depth_frame.frame_id}, "
              f"timestamp_ms={depth_frame.timestamp_ms}")

        print_depth_stats(depth_map)
        print_coverage_grid(depth_map)

        if rgb_frame is None:
            return

        print(f"\n--- MolmoPoint Localization (object_type='{OBJECT_TYPE}') ---")
        rgb_h, rgb_w = rgb_frame.shape[:2]
        ok, jpeg = cv2.imencode(".jpg", rgb_frame)
        if not ok:
            print("[depth_test] Failed to JPEG-encode RGB frame, skipping MolmoPoint call.")
            return

        image_b64 = base64.b64encode(jpeg.tobytes()).decode("utf-8")
        success, grasp_x, grasp_y, raw_data, _, _ = call_molmopoint(
            image_b64, OBJECT_TYPE, frame_width=rgb_w, frame_height=rgb_h
        )
        print(f"[depth_test] MolmoPoint raw response: {raw_data}")

        if not success or grasp_x is None:
            print(f"[depth_test] MolmoPoint did not find '{OBJECT_TYPE}' in this frame.")
            return

        print(f"[depth_test] MolmoPoint grasp pixel (RGB space): ({grasp_x:.1f}, {grasp_y:.1f})")
        report_grasp_pixel_depth(depth_map, grasp_x, grasp_y, rgb_w, rgb_h)

    finally:
        print("\n[depth_test] Cleaning up ConcurrentCapture...")
        capture.cleanup()


if __name__ == "__main__":
    main()
