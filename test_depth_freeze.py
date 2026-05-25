#!/usr/bin/env python3
"""
Diagnose depth freeze issue by monitoring concurrent capture state for 60 seconds.
Polls /api/debug/concurrent every 5 seconds to detect when frames stop arriving.
"""

import time
import requests
import json
from typing import List, Dict

def poll_diagnostics(flask_url: str = "http://localhost:5000") -> Dict:
    """Get current diagnostics from Flask app."""
    try:
        response = requests.get(f"{flask_url}/api/debug/concurrent", timeout=5)
        return response.json()
    except Exception as e:
        return {"error": str(e)}

def detect_stall(prev_state: Dict, curr_state: Dict, elapsed: int) -> str:
    """Detect if depth reader has stalled between measurements."""
    if "error" in curr_state:
        return f"ERROR: {curr_state['error']}"

    if "diagnostics" not in curr_state:
        return ""

    diag = curr_state.get("diagnostics", {})

    # Check if subprocess is dead
    if not diag.get("subprocess_alive"):
        return "SUBPROCESS DEAD"

    # Check if thread state changed to stalled
    if diag.get("thread_state") == "stalled":
        return f"THREAD STALLED ({diag.get('time_since_last_frame')}s since frame)"

    # Check if frame count hasn't increased
    if prev_state and "diagnostics" in prev_state:
        prev_count = prev_state["diagnostics"].get("frame_count", 0)
        curr_count = diag.get("frame_count", 0)
        if prev_count == curr_count:
            return f"NO NEW FRAMES (still at frame #{curr_count})"

    return ""

def main():
    flask_url = "http://localhost:5000"
    duration = 60
    poll_interval = 5

    print("="*70)
    print("Depth Freeze Diagnostic Test (60 seconds)")
    print("="*70)
    print(f"Polling {flask_url}/api/debug/concurrent every {poll_interval} seconds\n")

    start_time = time.time()
    prev_state = None
    measurements: List[tuple] = []
    stall_detected = False
    stall_time = None

    while time.time() - start_time < duration:
        elapsed = int(time.time() - start_time)
        state = poll_diagnostics(flask_url)
        measurements.append((elapsed, state))

        # Pretty print current state
        if "diagnostics" in state:
            diag = state["diagnostics"]
            stall_msg = detect_stall(prev_state, state, elapsed)
            status = "🔴 STALL!" if stall_msg else "✓"

            if stall_msg and not stall_detected:
                stall_detected = True
                stall_time = elapsed

            print(f"[{elapsed:3d}s] {status} Frames: {diag.get('frame_count'):4d} | "
                  f"Errors: {diag.get('error_count'):2d} | "
                  f"Timeouts: {diag.get('timeout_count'):2d} | "
                  f"Queue: {diag.get('queue_size'):1d} | "
                  f"FPS: {diag.get('fps', 0):.1f} | "
                  f"State: {diag.get('thread_state')}")

            if stall_msg:
                print(f"        └─ {stall_msg}")
        else:
            print(f"[{elapsed:3d}s] ✗ Error: {state.get('error', 'Unknown')}")

        prev_state = state
        time.sleep(poll_interval)

    # Summary
    print("\n" + "="*70)
    print("SUMMARY")
    print("="*70)

    if measurements:
        final_state = measurements[-1][1]
        if "diagnostics" in final_state:
            diag = final_state["diagnostics"]
            print(f"Total frames read:       {diag.get('frame_count')}")
            print(f"Total errors:            {diag.get('error_count')}")
            print(f"Total timeouts:          {diag.get('timeout_count')}")
            print(f"Final FPS:               {diag.get('fps')}")
            print(f"Final thread state:      {diag.get('thread_state')}")
            print(f"Subprocess alive:        {diag.get('subprocess_alive')}")
            print(f"Time since last frame:   {diag.get('time_since_last_frame')}s")

    if stall_detected:
        print(f"\n⚠️  STALL DETECTED at {stall_time} seconds")
    else:
        print(f"\n✓ No stalls detected during 60-second test")

    print("="*70)

if __name__ == "__main__":
    main()
