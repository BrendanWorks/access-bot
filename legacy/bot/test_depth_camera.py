#!/usr/bin/env python3
"""Standalone test of depth camera integration.

Tests depth capture, distance measurement, and 3D coordinate conversion.

Usage:
    python3 -m bot.test_depth_camera
    python3 -m bot.test_depth_camera --mock
    python3 -m bot.test_depth_camera -v
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from dotenv import load_dotenv


def main():
    """Main entry point for depth camera testing."""
    import os

    parser = argparse.ArgumentParser(
        description="Test Astra Pro depth camera integration",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  # Test with real Astra camera
  python3 -m bot.test_depth_camera

  # Test with mock depth (no hardware needed)
  python3 -m bot.test_depth_camera --mock

  # Verbose output with detailed stats
  python3 -m bot.test_depth_camera -v
        """,
    )
    parser.add_argument(
        "-v",
        "--verbose",
        action="store_true",
        help="Print detailed debug output",
    )
    parser.add_argument(
        "--mock",
        action="store_true",
        help="Force mock mode (no hardware required)",
    )
    parser.add_argument(
        "-n",
        "--num-frames",
        type=int,
        default=10,
        help="Number of frames to capture (default: 10)",
    )

    args = parser.parse_args()

    # Set environment variable BEFORE loading config
    if args.mock:
        os.environ["PORCH_MOCK"] = "1"

    # Load environment variables from .env file AFTER parsing args
    search_paths = [
        Path.cwd() / ".env",
        Path(__file__).parent.parent / ".env",  # project root
    ]
    for path in search_paths:
        if path.exists():
            load_dotenv(path, override=False)  # Don't override PORCH_MOCK
            break

    # Now import modules that depend on environment variables
    from .config import CONFIG
    from .depth_camera import DepthCamera

    return test_depth_camera(
        verbose=args.verbose,
        mock=args.mock,
        num_frames=args.num_frames,
    )


def test_depth_camera(
    verbose: bool = False,
    mock: bool = False,
    num_frames: int = 10,
) -> int:
    """Run depth camera test.

    Args:
        verbose: Print detailed debug info
        mock: Force mock mode
        num_frames: Number of frames to capture

    Returns:
        0 on success, 1 on failure
    """
    from pathlib import Path
    from .config import CONFIG
    from .depth_camera import DepthCamera
    import numpy as np

    # Load environment variables
    search_paths = [
        Path.cwd() / ".env",
        Path(__file__).parent.parent / ".env",
    ]
    for path in search_paths:
        if path.exists():
            import os
            from dotenv import load_dotenv
            load_dotenv(path, override=True)
            break

    print("=" * 60)
    print("Depth Camera Integration Test")
    print("=" * 60)

    # Initialize depth camera
    print("\n🎥 Initializing depth camera...")
    try:
        if verbose:
            print(f"   Mock mode: {CONFIG.mock_hardware}")
            print(f"   Camera width: {CONFIG.camera_width}")
            print(f"   Camera height: {CONFIG.camera_height}")

        depth_camera = DepthCamera()
        print("   ✓ Depth camera initialized")

        if verbose:
            print(f"   Backend: {depth_camera._backend}")
            print(f"   Camera intrinsics:")
            print(f"     fx={depth_camera.fx:.1f}, fy={depth_camera.fy:.1f}")
            print(f"     cx={depth_camera.cx:.1f}, cy={depth_camera.cy:.1f}")

    except Exception as e:
        print(f"   ❌ Failed to initialize depth camera: {e}")
        return 1

    # Capture frames
    print(f"\n📊 Capturing {num_frames} depth frames...")
    frames = []
    try:
        for i in range(num_frames):
            frame = depth_camera.capture_depth()
            frames.append(frame)
            print(f"   Frame {i+1:2d}: {frame.depth_map.shape[0]}x{frame.depth_map.shape[1]}, "
                  f"depth range: {frame.depth_map.min()}-{frame.depth_map.max()} mm")

        if not frames:
            print("   ❌ No frames captured")
            return 1

        print(f"   ✓ Captured {len(frames)} frames")

    except Exception as e:
        print(f"   ❌ Capture failed: {e}")
        return 1

    # Analyze first frame
    print("\n📈 Analyzing first frame...")
    try:
        frame = frames[0]
        depth_map = frame.depth_map

        # Statistics
        valid_pixels = depth_map[depth_map > 0]
        if len(valid_pixels) == 0:
            print("   ❌ No valid depth data (all zeros)")
            return 1

        min_depth = float(valid_pixels.min())
        max_depth = float(valid_pixels.max())
        mean_depth = float(valid_pixels.mean())
        median_depth = float(np.median(valid_pixels))

        print(f"   Frame {frame.frame_id} @ {frame.timestamp_ms}ms")
        print(f"   Resolution: {frame.depth_map.shape[1]}x{frame.depth_map.shape[0]}")
        print(f"   Valid pixels: {len(valid_pixels)} / {depth_map.size}")
        print(f"   Depth range: {min_depth:.0f} - {max_depth:.0f} mm")
        print(f"   Mean depth:  {mean_depth:.0f} mm")
        print(f"   Median depth: {median_depth:.0f} mm")

        # Center distance
        center_distance = depth_camera.center_distance_mm(depth_map)
        if center_distance:
            print(f"   Center distance: {center_distance} mm ({center_distance/1000:.2f} m)")
        else:
            print(f"   Center distance: No valid depth")

        # 3D coordinates at center
        height, width = depth_map.shape[:2]
        center_x = width // 2
        center_y = height // 2
        if center_distance:
            point_3d = depth_camera.pixel_to_3d(center_x, center_y, center_distance)
            print(f"   3D Position (center):")
            print(f"     X: {point_3d.x_mm:.1f} mm")
            print(f"     Y: {point_3d.y_mm:.1f} mm")
            print(f"     Z: {point_3d.z_mm:.1f} mm")

        # Depth distribution
        print(f"\n   Depth distribution:")
        bins = [
            (300, 500, "Very close"),
            (500, 1000, "Close"),
            (1000, 2000, "Medium"),
            (2000, 5000, "Far"),
            (5000, 10000, "Very far"),
        ]
        for min_d, max_d, label in bins:
            count = np.sum((depth_map >= min_d) & (depth_map < max_d))
            pct = 100 * count / depth_map.size
            bar = "█" * int(pct / 2)
            print(f"     {label:10s} ({min_d:5d}-{max_d:5d}mm): {pct:5.1f}% {bar}")

    except Exception as e:
        print(f"   ❌ Analysis failed: {e}")
        return 1

    # Performance metrics
    print("\n⚡ Performance metrics:")
    try:
        timestamps = [f.timestamp_ms for f in frames]
        intervals = np.diff(timestamps)
        fps = 1000 / np.mean(intervals) if len(intervals) > 0 else 0
        print(f"   Frame intervals: {np.mean(intervals):.1f} ± {np.std(intervals):.1f} ms")
        print(f"   Average FPS: {fps:.1f}")

    except Exception as e:
        print(f"   ⚠️  Could not calculate performance: {e}")

    # Cleanup
    print("\n🧹 Cleaning up...")
    try:
        depth_camera.close()
        print("   ✓ Depth camera closed")
    except Exception as e:
        print(f"   ⚠️  Cleanup warning: {e}")

    print("\n✅ Depth camera test successful!")
    print("=" * 60)
    return 0


if __name__ == "__main__":
    sys.exit(main())
