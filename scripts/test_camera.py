"""Capture a frame from the CSI camera and save as data/test_images/camera_test.jpg.

    python scripts/test_camera.py
"""

import os
import sys

from bot.camera import Camera


def main():
    out_dir = "data/test_images"
    os.makedirs(out_dir, exist_ok=True)
    out_path = os.path.join(out_dir, "camera_test.jpg")

    print("Capturing frame...")
    cam = Camera()
    try:
        jpeg = cam.capture_jpeg()
        with open(out_path, "wb") as f:
            f.write(jpeg)
        print(f"Wrote {out_path} ({len(jpeg)} bytes)")
    finally:
        cam.close()


if __name__ == "__main__":
    sys.exit(main() or 0)
