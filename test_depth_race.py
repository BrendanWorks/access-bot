#!/usr/bin/env python3
"""Test script to trigger depth reticle race condition and capture logs."""

import requests
import time
import base64
from pathlib import Path

BASE_URL = "http://localhost:5002"
TEST_IMAGE = Path("/Users/brendanworks/porch-patrol/data/test_images/RXUpperCenter.jpeg")

def load_image_b64(path):
    with open(path, "rb") as f:
        return base64.b64encode(f.read()).decode()

def run_inference():
    """Start inference search pipeline."""
    response = requests.post(
        f"{BASE_URL}/api/inference/search",
        json={"object_type": "object"},
        timeout=30
    )
    return response.json()

def select_test_image(idx):
    """Select a test image to use."""
    response = requests.post(
        f"{BASE_URL}/api/test-image/select/{idx}",
        timeout=10
    )
    return response.json()

def poll_state(poll_count=50, poll_interval=0.1):
    """Poll inference state multiple times."""
    states = []
    for i in range(poll_count):
        try:
            response = requests.get(f"{BASE_URL}/api/inference/state", timeout=10)
            state = response.json()
            states.append(state)
            time.sleep(poll_interval)
        except Exception as e:
            print(f"Poll {i} error: {e}")
    return states

def main():
    print("=== Depth Reticle Race Condition Test ===\n")

    # Select test image index 0 (or available image)
    print("Selecting test image...")
    select_result = select_test_image(0)
    print(f"Image select result: {select_result}\n")

    # Run 5-10 inferences back-to-back to create timing pressure
    for run_num in range(1, 8):
        print(f"\n--- Run {run_num} ---")
        print(f"[{time.time():.3f}] Starting inference...")

        try:
            result = run_inference()
            print(f"[{time.time():.3f}] Inference started, polling state...")
            print(f"Start result: {result}")

            # Poll state rapidly to catch "measuring..." state
            states = poll_state(poll_count=80, poll_interval=0.05)

            # Look for depth readings
            depth_values = []
            for state in states:
                grasp_pt = state.get("steps", {}).get("molmopoint", {}).get("grasp_point")
                depth = state.get("depth_at_grasp_mm")
                if depth is not None:
                    depth_values.append(depth)
                    print(f"  Depth read: {depth} mm")

            if depth_values:
                print(f"  ✓ Got {len(depth_values)} depth readings")
            else:
                print(f"  (no depth readings in this run)")

            print(f"[{time.time():.3f}] Run {run_num} complete")
        except Exception as e:
            print(f"Error in run {run_num}: {e}")

        time.sleep(0.5)  # Small delay between runs

    print("\n=== Test complete, check /tmp/flask_debug.log for depth read logs ===")

if __name__ == "__main__":
    main()
