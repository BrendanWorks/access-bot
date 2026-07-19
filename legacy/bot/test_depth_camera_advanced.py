#!/usr/bin/env python3
"""Advanced depth camera test with detailed pyorbbecsdk diagnostics.

This test script validates the depth camera integration and provides
detailed information about what's working and what's not.

Usage:
    python3 -m bot.test_depth_camera_advanced        # Real hardware
    python3 -m bot.test_depth_camera_advanced --mock # Mock mode
    python3 -m bot.test_depth_camera_advanced -v     # Verbose output
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from dotenv import load_dotenv


def main():
    """Main entry point."""
    # Load environment variables
    search_paths = [
        Path.cwd() / ".env",
        Path(__file__).parent.parent / ".env",
    ]
    for path in search_paths:
        if path.exists():
            load_dotenv(path, override=True)
            break

    parser = argparse.ArgumentParser(
        description="Advanced Astra Pro depth camera diagnostics",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  # Full diagnostic with real hardware
  python3 -m bot.test_depth_camera_advanced

  # Test with mock (no hardware needed)
  python3 -m bot.test_depth_camera_advanced --mock

  # Verbose output with API exploration
  python3 -m bot.test_depth_camera_advanced -v

  # Discover pyorbbecsdk API details
  python3 -m bot.test_depth_camera_advanced --discover-api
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
        default=5,
        help="Number of frames to capture (default: 5)",
    )
    parser.add_argument(
        "--discover-api",
        action="store_true",
        help="Discover pyorbbecsdk API without capturing frames",
    )

    args = parser.parse_args()

    if args.discover_api:
        return discover_pyorbbecsdk_api(verbose=args.verbose)
    else:
        return test_depth_camera(
            verbose=args.verbose,
            mock=args.mock,
            num_frames=args.num_frames,
        )


def discover_pyorbbecsdk_api(verbose: bool = False) -> int:
    """Discover and document the pyorbbecsdk API.

    This helps understand what device enumeration methods are available.
    """
    print("=" * 70)
    print("PyOrbbecsdk API Discovery")
    print("=" * 70)

    # Try to import
    print("\n🔍 Import Test:")
    try:
        import pyorbbecsdk as ob
        print("   ✓ pyorbbecsdk imported successfully")
        if verbose:
            print(f"   Location: {ob.__file__}")
    except ImportError as e:
        print(f"   ✗ Failed to import: {e}")
        return 1

    # Try to create context
    print("\n🔍 Context Creation:")
    try:
        ctx = ob.Context()
        print("   ✓ Context() created")
    except Exception as e:
        print(f"   ✗ Failed: {e}")
        return 1

    # Query devices
    print("\n🔍 Device Query:")
    try:
        devices = ctx.query_devices()
        print(f"   ✓ ctx.query_devices() succeeded")
        print(f"   Type: {type(devices).__name__}")
        if verbose:
            print(f"   Type path: {type(devices)}")
    except Exception as e:
        print(f"   ✗ Failed: {e}")
        return 1

    # Inspect DeviceList methods
    print("\n🔍 DeviceList Methods:")
    all_methods = [x for x in dir(devices) if not x.startswith('_')]
    if verbose:
        print(f"   All methods: {all_methods}")
    else:
        # Show only potentially useful methods
        useful = [
            m for m in all_methods
            if any(
                keyword in m.lower()
                for keyword in ['device', 'get', 'list', 'count', 'index', 'uid']
            )
        ]
        print(f"   Relevant methods: {useful}")

    # Test enumeration patterns
    print("\n🔍 Enumeration Patterns:")

    # Try iteration
    print("   Pattern 1: for device in devices")
    try:
        count = 0
        for device in devices:
            count += 1
            if verbose:
                print(f"      Device {count - 1}: {type(device).__name__}")
            if count >= 1 and not verbose:
                break
        if count > 0:
            print(f"      ✓ Iterable (found {count} device(s))")
        else:
            print(f"      ✗ No devices found")
    except TypeError:
        print(f"      ✗ Not iterable")
    except Exception as e:
        print(f"      ✗ Error: {e}")

    # Try indexing
    print("   Pattern 2: devices[0]")
    try:
        device = devices[0]
        print(f"      ✓ Indexable - got {type(device).__name__}")
    except TypeError:
        print(f"      ✗ Not subscriptable")
    except (IndexError, KeyError) as e:
        print(f"      ✗ Index/Key error: {e}")
    except Exception as e:
        print(f"      ✗ Error: {e}")

    # Try get_device_by_index
    print("   Pattern 3: devices.get_device_by_index(0)")
    try:
        device = devices.get_device_by_index(0)
        print(f"      ✓ Method exists - got {type(device).__name__}")
    except AttributeError:
        print(f"      ✗ Method doesn't exist")
    except IndexError:
        print(f"      ✗ No device at index 0")
    except Exception as e:
        print(f"      ✗ Error: {e}")

    print("\n" + "=" * 70)
    print("✅ API discovery complete. Use findings to update device enumeration.")
    print("=" * 70)
    return 0


def test_depth_camera(
    verbose: bool = False,
    mock: bool = False,
    num_frames: int = 5,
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

    # Load environment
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

    print("=" * 70)
    print("Astra Pro Depth Camera Test")
    print("=" * 70)

    # Initialize depth camera
    print("\n🎥 Initializing depth camera...")
    try:
        if verbose:
            print(f"   Mock mode: {mock}")
            print(f"   Camera res: {CONFIG.camera_width}x{CONFIG.camera_height}")

        if mock:
            CONFIG.mock_hardware = True

        depth_camera = DepthCamera()
        print("   ✓ Depth camera initialized")

        if verbose and depth_camera._backend:
            print(f"   Backend: {depth_camera._backend}")
            print(f"   Intrinsics:")
            print(f"     fx={depth_camera.fx:.1f}, fy={depth_camera.fy:.1f}")
            print(f"     cx={depth_camera.cx:.1f}, cy={depth_camera.cy:.1f}")

    except Exception as e:
        print(f"   ✗ Failed to initialize: {e}")
        if verbose:
            import traceback
            traceback.print_exc()
        return 1

    # Capture frames
    print(f"\n📊 Capturing {num_frames} frames...")
    frames = []
    try:
        for i in range(num_frames):
            frame = depth_camera.capture_depth()
            frames.append(frame)
            h, w = frame.depth_map.shape[:2]
            depth_min, depth_max = frame.depth_map.min(), frame.depth_map.max()
            print(f"   Frame {i+1}: {w}x{h}, depth {depth_min}-{depth_max}mm")

        if not frames:
            print("   ✗ No frames captured")
            return 1

        print(f"   ✓ Captured {len(frames)} frames successfully")

    except Exception as e:
        print(f"   ✗ Capture failed: {e}")
        if verbose:
            import traceback
            traceback.print_exc()
        return 1

    # Analyze first frame
    print("\n📈 Analyzing first frame...")
    try:
        frame = frames[0]
        depth_map = frame.depth_map

        valid = depth_map[depth_map > 0]
        if len(valid) == 0:
            print("   ⚠️  All depth values are zero")
            return 1

        print(f"   Frame ID: {frame.frame_id}")
        print(f"   Valid pixels: {len(valid)} / {depth_map.size}")
        print(f"   Range: {valid.min()}-{valid.max()} mm")
        print(f"   Mean: {valid.mean():.0f} mm, Median: {np.median(valid):.0f} mm")

        # Center distance
        center_dist = depth_camera.center_distance_mm(depth_map)
        if center_dist:
            print(f"   Center distance: {center_dist} mm ({center_dist/1000:.2f} m)")

            # 3D point at center
            h, w = depth_map.shape[:2]
            point_3d = depth_camera.pixel_to_3d(w // 2, h // 2, center_dist)
            print(f"   3D position (center): X={point_3d.x_mm:.1f}, Y={point_3d.y_mm:.1f}, Z={point_3d.z_mm:.1f} mm")
        else:
            print(f"   Center distance: Invalid (no depth)")

    except Exception as e:
        print(f"   ✗ Analysis failed: {e}")
        if verbose:
            import traceback
            traceback.print_exc()
        return 1

    # Performance
    print("\n⚡ Performance:")
    try:
        times = [f.timestamp_ms for f in frames]
        if len(times) > 1:
            intervals = np.diff(times)
            fps = 1000 / np.mean(intervals)
            print(f"   Interval: {np.mean(intervals):.1f}ms (±{np.std(intervals):.1f}ms)")
            print(f"   FPS: {fps:.1f}")
    except:
        pass

    # Cleanup
    print("\n🧹 Cleanup...")
    try:
        depth_camera.close()
        print("   ✓ Camera closed")
    except Exception as e:
        print(f"   ⚠️  Cleanup error: {e}")

    print("\n" + "=" * 70)
    print("✅ Depth camera test complete!")
    print("=" * 70)
    return 0


if __name__ == "__main__":
    sys.exit(main())
