#!/usr/bin/env python3
"""
calibration_snapshot.py

Capture a single paired RGB + depth snapshot and render them for eyeballing
RGB/depth edge alignment.

Outputs (written next to this script in ~/porch-patrol/tools/):
  rgb.png          - the raw RGB frame
  depth_scaled.png - depth upscaled to 1280x720 (INTER_NEAREST), 8-bit grayscale
  depth_edges.png  - Canny edges of the scaled depth
  composite.png    - RGB | depth_edges side by side

Run this on the Jetson (it needs the Astra Pro + depth wrapper).
"""

import os
import sys
import time

import cv2
import numpy as np

# Make the repo root importable so we can reuse the capture stack.
THIS_DIR = os.path.dirname(os.path.abspath(__file__))
REPO_ROOT = os.path.dirname(THIS_DIR)
sys.path.insert(0, REPO_ROOT)

from concurrent_capture import ConcurrentCapture  # noqa: E402

RGB_W, RGB_H = 1280, 720
DEPTH_WRAPPER = os.path.join(REPO_ROOT, "depth_wrapper")


def grab_pair(cap, timeout_s=15.0):
    """Poll until we have both an RGB frame and a depth frame, or time out."""
    deadline = time.time() + timeout_s
    rgb, depth = None, None
    while time.time() < deadline:
        color, depth_frame = cap.get_frames()
        if color is not None:
            rgb = color
        if depth_frame is not None:
            depth = depth_frame.depth_map
        if rgb is not None and depth is not None:
            return rgb, depth
        time.sleep(0.03)
    return rgb, depth


def main():
    SHIFT_X = 20   # positive = shift depth edges right
    SHIFT_Y = 30   # positive = shift depth edges down

    print(f"[calib] Using depth wrapper: {DEPTH_WRAPPER}")
    cap = ConcurrentCapture(DEPTH_WRAPPER)
    try:
        rgb, depth = grab_pair(cap)
    finally:
        cap.cleanup()

    if rgb is None:
        print("[calib] ERROR: no RGB frame captured")
        sys.exit(1)
    if depth is None:
        print("[calib] ERROR: no depth frame captured")
        sys.exit(1)

    print(f"[calib] RGB shape: {rgb.shape}, depth shape: {depth.shape} dtype {depth.dtype}")

    # --- RGB ---
    rgb_out = rgb if (rgb.shape[1], rgb.shape[0]) == (RGB_W, RGB_H) \
        else cv2.resize(rgb, (RGB_W, RGB_H))

    # --- Depth: denoise then scale up to RGB resolution ---
    # Bilateral filter on the raw 160x120 depth (float32 for filtering, back to
    # uint16) to smooth sensor noise while preserving depth discontinuities.
    depth_float = depth.astype(np.float32)
    depth_filtered = cv2.bilateralFilter(depth_float, d=5, sigmaColor=50, sigmaSpace=5)
    depth_denoised = depth_filtered.astype(np.uint16)

    # Upscale with linear interpolation for smoother gradients.
    depth_scaled_raw = cv2.resize(depth_denoised, (RGB_W, RGB_H), interpolation=cv2.INTER_LINEAR)

    # Normalize to 8-bit for visualization + edge detection. Ignore zeros
    # (invalid/no-return pixels) when computing the range so the gradient is useful.
    valid = depth_scaled_raw[depth_scaled_raw > 0]
    if valid.size:
        dmin, dmax = int(valid.min()), int(valid.max())
    else:
        dmin, dmax = 0, 1
    span = max(dmax - dmin, 1)
    depth_8u = np.clip((depth_scaled_raw.astype(np.int32) - dmin) * 255 / span, 0, 255).astype(np.uint8)
    depth_8u[depth_scaled_raw == 0] = 0  # keep invalid pixels black

    # --- Morphological gradient edges on the scaled depth (dilate minus erode) ---
    kernel = cv2.getStructuringElement(cv2.MORPH_RECT, (3, 3))
    dilated = cv2.dilate(depth_8u, kernel)
    eroded = cv2.erode(depth_8u, kernel)
    morph_grad = cv2.subtract(dilated, eroded)
    edges = (morph_grad > 15).astype(np.uint8) * 255

    # Strip the frame-border artifact (depth sensor invalid edges).
    edges[:20, :] = 0
    edges[-20:, :] = 0
    edges[:, :20] = 0
    edges[:, -20:] = 0

    # Apply tunable RGB/depth alignment shift before overlaying.
    if SHIFT_X != 0 or SHIFT_Y != 0:
        edges = np.roll(edges, SHIFT_Y, axis=0)
        edges = np.roll(edges, SHIFT_X, axis=1)

    # --- Composite: RGB | depth edges ---
    edges_bgr = cv2.cvtColor(edges, cv2.COLOR_GRAY2BGR)
    composite = cv2.hconcat([rgb_out, edges_bgr])

    # --- Overlay: depth edges burned onto the RGB as red lines (BGR red = 0,0,255) ---
    overlay = rgb_out.copy()
    overlay[edges > 0] = (0, 0, 255)

    out = lambda name: os.path.join(THIS_DIR, name)
    cv2.imwrite(out("rgb.png"), rgb_out)
    cv2.imwrite(out("depth_scaled.png"), depth_8u)
    cv2.imwrite(out("depth_edges.png"), edges)
    cv2.imwrite(out("composite.png"), composite)
    cv2.imwrite(out("overlay.png"), overlay)

    print("[calib] Wrote rgb.png, depth_scaled.png, depth_edges.png, composite.png, overlay.png")


if __name__ == "__main__":
    main()
