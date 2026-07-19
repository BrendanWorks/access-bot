#!/usr/bin/env python3
"""Test script to verify depth reticle fix on Jetson."""

import requests
import time
import sys

JETSON_IP = "192.168.0.174"
BASE_URL = f"http://{JETSON_IP}:5002"

def select_test_image(idx):
    """Select a test image on Jetson."""
    try:
        response = requests.post(
            f"{BASE_URL}/api/test-image/select/{idx}",
            timeout=10
        )
        return response.json()
    except Exception as e:
        print(f"ERROR selecting image: {e}")
        return None

def start_inference():
    """Start inference search pipeline."""
    try:
        response = requests.post(
            f"{BASE_URL}/api/inference/search",
            json={"object_type": "object"},
            timeout=30
        )
        return response.json()
    except Exception as e:
        print(f"ERROR starting inference: {e}")
        return None

def poll_state(poll_count=100, poll_interval=0.05):
    """Poll inference state."""
    states = []
    for i in range(poll_count):
        try:
            response = requests.get(f"{BASE_URL}/api/inference/state", timeout=10)
            state = response.json()
            states.append(state)
            time.sleep(poll_interval)
        except Exception as e:
            pass
    return states

def main():
    print(f"=== Depth Reticle Fix Test on Jetson {JETSON_IP} ===\n")

    # Select a test image
    print("Selecting test image...")
    select_result = select_test_image(0)
    if not select_result:
        print("Failed to select image")
        return
    print(f"✓ Selected: {select_result.get('image')}\n")

    # Run 8 inferences
    for run_num in range(1, 9):
        print(f"--- Run {run_num} ---")
        start_time = time.time()

        # Start inference
        start_result = start_inference()
        if not start_result or "error" in str(start_result).lower():
            print(f"  ✗ Failed to start: {start_result}")
            continue

        print(f"  Inference started, polling state...")

        # Poll state rapidly
        states = poll_state(poll_count=100, poll_interval=0.05)

        # Check for depth readings
        depth_values = []
        for state in states:
            depth = state.get("depth_at_grasp_mm")
            if depth is not None and isinstance(depth, (int, float)):
                depth_values.append(depth)

        elapsed = time.time() - start_time

        if depth_values:
            print(f"  ✓ Reticle cleared: {len(depth_values)} depth readings, final={depth_values[-1]:.1f}mm, time={elapsed:.1f}s")
        else:
            print(f"  ✗ Reticle stuck: no depth readings after {elapsed:.1f}s")

        time.sleep(0.5)

    print(f"\n=== Test complete ===")
    print(f"Check Jetson logs: sshpass -p <jetson-password> ssh jetson@{JETSON_IP} 'grep DEPTH /tmp/flask.log | tail -50'")

if __name__ == "__main__":
    main()
