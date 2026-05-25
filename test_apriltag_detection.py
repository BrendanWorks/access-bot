#!/usr/bin/env python3
"""Test AprilTag detection with camera or test image.

Usage:
    # Test with live camera
    python3 test_apriltag_detection.py --camera

    # Test with image file
    python3 test_apriltag_detection.py --image path/to/image.jpg
"""

import sys
import argparse
from pathlib import Path
import time

# Test if dependencies are available
try:
    from bot.inference_client import DroppedObjectClient
    from bot.depth_camera_orbbecsdk import DepthCamera
    import cv2
    import numpy as np
except ImportError as e:
    print(f"ERROR: Missing dependency: {e}")
    print("Make sure you're in the porch-patrol directory with venv activated")
    sys.exit(1)


def test_with_camera():
    """Test AprilTag detection with live camera."""
    print("📹 Opening camera...")

    try:
        depth_cam = DepthCamera()
    except Exception as e:
        print(f"❌ Failed to initialize camera: {e}")
        print("   Make sure Orbbec camera is connected and not in use")
        return False

    print("✓ Camera initialized")
    print("📸 Capturing frame...")

    try:
        frame = depth_cam.read_frame()
        if frame is None:
            print("❌ Failed to capture frame")
            return False
    except Exception as e:
        print(f"❌ Capture failed: {e}")
        return False

    print("✓ Frame captured")

    # Convert to JPEG
    success, jpeg_bytes = cv2.imencode(".jpg", frame.color_data)
    if not success:
        print("❌ Failed to encode JPEG")
        return False

    # Run detection
    return run_detection(jpeg_bytes.tobytes(), "Live Camera")


def test_with_image(image_path: str):
    """Test AprilTag detection with an image file."""
    image_path = Path(image_path)

    if not image_path.exists():
        print(f"❌ Image not found: {image_path}")
        return False

    print(f"🖼️  Loading image: {image_path}...")

    try:
        img = cv2.imread(str(image_path))
        if img is None:
            print(f"❌ Failed to load image: {image_path}")
            return False
    except Exception as e:
        print(f"❌ Error loading image: {e}")
        return False

    print("✓ Image loaded")

    # Convert to JPEG
    success, jpeg_bytes = cv2.imencode(".jpg", img)
    if not success:
        print("❌ Failed to encode JPEG")
        return False

    return run_detection(jpeg_bytes.tobytes(), f"Image: {image_path.name}")


def run_detection(jpeg_bytes: bytes, source: str) -> bool:
    """Run AprilTag detection on JPEG bytes.

    Args:
        jpeg_bytes: Raw JPEG image data
        source: String describing the image source (for logging)

    Returns:
        True if detection succeeded, False otherwise
    """
    print(f"\n🔍 Running AprilTag detection ({source})...")
    start_time = time.time()

    try:
        client = DroppedObjectClient(use_apriltags=True)
    except Exception as e:
        print(f"❌ Failed to initialize detection client: {e}")
        return False

    # Check if AprilTag support is available
    if not client.use_apriltags:
        print(
            "⚠️  AprilTag support disabled (pupil-apriltags not installed or failed to load)"
        )
        return False

    print(f"✓ Detector ready: {client.apriltag_detector}")

    try:
        result = client.classify_and_grasp(jpeg_bytes)
    except Exception as e:
        print(f"❌ Detection failed: {e}")
        import traceback

        traceback.print_exc()
        return False

    latency = time.time() - start_time

    # Display results
    print("\n" + "=" * 70)
    print("✅ DETECTION RESULTS")
    print("=" * 70)
    print(f"Source:              {result.source}")
    print(f"Latency:             {latency*1000:.1f}ms")

    if result.source == "apriltag":
        print(f"\n🎯 AprilTag Detected:")
        print(f"  Tag ID:            {result.apriltag_id}")
        print(f"  Confidence:        {result.confidence:.2f} (0.0-1.0)")
        print(f"  Pixel position:    ({result.image_center_pixel_x:.0f}, {result.image_center_pixel_y:.0f})")
        print(f"  Location:          {result.location}")
        if result.apriltag_pose:
            pos = result.apriltag_pose.get("position", [0, 0, 0])
            print(f"  3D position:       [{pos[0]:.3f}, {pos[1]:.3f}, {pos[2]:.3f}] meters")
        print(f"\n  Motor commands would be:")
        print(f"    - Pan (left/right):  {result.image_center_pixel_x:.0f} pixels → {_pixel_to_angle(result.image_center_pixel_x)}°")
        print(f"    - Tilt (up/down):    {result.image_center_pixel_y:.0f} pixels → {_pixel_to_angle(result.image_center_pixel_y)}°")
        return True
    else:
        print(f"\n⚠️  No AprilTag detected, using fallback: {result.source}")
        print(f"  Object type:       {result.object_type}")
        print(f"  Grasp point:       {result.grasp_point}")
        print(f"  Approach angle:    {result.approach_angle}")
        return False


def _pixel_to_angle(pixel_pos: float, image_width: int = 1280, max_angle: float = 45.0) -> float:
    """Convert pixel position to servo angle (rough estimate).

    Args:
        pixel_pos: X or Y pixel position (0 to image_width)
        image_width: Image width in pixels (default 1280)
        max_angle: Max servo angle (default 45°)

    Returns:
        Servo angle in degrees (-max_angle to +max_angle)
    """
    center = image_width / 2
    offset = pixel_pos - center
    angle = (offset / center) * max_angle
    return angle


def main():
    """Main entry point."""
    parser = argparse.ArgumentParser(description="Test AprilTag detection")
    parser.add_argument(
        "--camera",
        action="store_true",
        help="Use live camera (requires Orbbec camera connected)",
    )
    parser.add_argument(
        "--image", type=str, help="Test with image file (path to .jpg or .png)"
    )
    args = parser.parse_args()

    print("=" * 70)
    print("AprilTag Detection Test - Porch Patrol Robot")
    print("=" * 70)
    print()

    if args.camera:
        success = test_with_camera()
    elif args.image:
        success = test_with_image(args.image)
    else:
        print("Usage:")
        print("  python3 test_apriltag_detection.py --camera")
        print("  python3 test_apriltag_detection.py --image <path>")
        print()
        print("Examples:")
        print("  python3 test_apriltag_detection.py --camera")
        print("  python3 test_apriltag_detection.py --image data/test_images/prescription_bottle.jpg")
        return

    print("\n" + "=" * 70)
    if success:
        print("✅ Test PASSED - AprilTag detected successfully")
    else:
        print("❌ Test FAILED - No AprilTag detected")
    print("=" * 70)


if __name__ == "__main__":
    main()
