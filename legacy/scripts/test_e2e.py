"""End-to-end smoke test: capture a frame, send to Modal, print the decision.

    python scripts/test_e2e.py
"""

import os
import sys
import time

from bot.camera import Camera
from bot.client import ModalClient


def main():
    if not os.environ.get("PORCH_ENDPOINT_URL"):
        print("ERROR: set PORCH_ENDPOINT_URL first.")
        sys.exit(1)

    cam = Camera()
    client = ModalClient()

    try:
        print("Capturing frame...")
        jpeg = cam.capture_jpeg()
        print(f"  {len(jpeg)} bytes")

        print("Calling Modal...")
        t0 = time.time()
        result = client.reason(jpeg)
        print(f"  {(time.time() - t0) * 1000:.0f}ms round-trip")

        print()
        print(f"Classification: {result.classification}")
        print(f"Confidence:     {result.confidence}")
        print(f"Reasoning:      {result.reasoning}")
        print(f"Actions:        {result.actions}")
        print(f"Model latency:  {result.latency_ms}ms")
    finally:
        cam.close()


if __name__ == "__main__":
    main()
