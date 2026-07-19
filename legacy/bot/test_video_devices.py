#!/usr/bin/env python3
"""Diagnostic script to test available video devices."""

import cv2
import os
import sys

def test_video_devices():
    """Test which /dev/video* devices exist and can be opened."""
    print("🔍 Testing available video devices...")
    print("=" * 60)

    # Check /dev/video* files
    video_devices = []
    for i in range(10):
        dev_path = f"/dev/video{i}"
        if os.path.exists(dev_path):
            video_devices.append(i)

    print(f"📂 Found /dev/video devices: {video_devices}")
    print()

    # Try to open each device
    for device_id in video_devices:
        print(f"🎥 Testing /dev/video{device_id}...")
        try:
            cap = cv2.VideoCapture(device_id)

            if cap.isOpened():
                width = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
                height = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
                fps = cap.get(cv2.CAP_PROP_FPS)

                # Try to read a frame
                ret, frame = cap.read()
                frame_status = "✓ Read OK" if ret else "✗ Read failed"

                print(f"  Status: ✓ Opened")
                print(f"  Resolution: {width}x{height}")
                print(f"  FPS: {fps}")
                print(f"  Frame: {frame_status}")

                if width > 0 and height > 0 and ret:
                    print(f"  ✅ Device {device_id} is usable!")
                elif width == 0 or height == 0:
                    print(f"  ⚠️  Device {device_id} opened but resolution is 0x0 (not ready?)")
                else:
                    print(f"  ⚠️  Device {device_id} opened but can't read frames")

                cap.release()
            else:
                print(f"  Status: ✗ Failed to open")
        except Exception as e:
            print(f"  Error: {e}")

        print()

    print("=" * 60)
    if not video_devices:
        print("❌ No /dev/video devices found!")
        return False
    return True

if __name__ == "__main__":
    success = test_video_devices()
    sys.exit(0 if success else 1)
