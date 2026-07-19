#!/usr/bin/env python3
"""
Enhanced diagnostic test to pinpoint exactly where the depth reader stalls.
Runs for up to 300 seconds and logs each frame's stage completion times.
"""

import sys
import time
import logging
from concurrent_capture import start_capture_system, capture_frame, stop_capture_system

# Enhanced logging to capture all diagnostics
logging.basicConfig(
    level=logging.DEBUG,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    handlers=[
        logging.FileHandler('/tmp/depth_diagnosis.log'),
        logging.StreamHandler()
    ]
)
logger = logging.getLogger(__name__)

def run_extended_diagnostic_test(depth_wrapper_path: str, duration: int = 300):
    """
    Run extended diagnostic test to isolate stall point.

    This test:
    - Logs every frame read attempt with timestamp
    - Tracks which stage times out (if any)
    - Records the exact frame where stall occurs
    - Monitors subprocess health continuously

    Args:
        depth_wrapper_path: Path to compiled depth_wrapper executable
        duration: How long to run (default 300 seconds = 5 minutes)
    """
    print(f"\n{'='*80}")
    print(f"ENHANCED DEPTH STALL DIAGNOSTIC TEST - {duration} seconds")
    print(f"{'='*80}\n")
    print(f"Logging to: /tmp/depth_diagnosis.log")
    print(f"Start time: {time.strftime('%Y-%m-%d %H:%M:%S')}")
    print()

    try:
        rgb_cap, depth_proc, depth_q, rgb_idx, depth_reader = start_capture_system(depth_wrapper_path)

        start_time = time.time()
        frame_count = 0
        last_status_time = start_time
        last_frame_time = start_time
        status_interval = 5.0  # Print status every 5 seconds

        print(f"[READY] Capture system initialized, beginning {duration}s test...\n")

        while time.time() - start_time < duration:
            now = time.time()

            # Get frames (this is where the stall would be detected)
            color, depth, (rgb_ts, depth_ts) = capture_frame(rgb_cap, depth_q)

            if depth is not None:
                frame_count += 1
                last_frame_time = now

            # Print status every 5 seconds
            if now - last_status_time >= status_interval:
                elapsed = now - start_time
                reader_state = depth_reader.get_state()

                print(f"\n[{elapsed:6.1f}s] Frame #{frame_count:5d} | "
                      f"Thread: {reader_state['thread_state']:8s} | "
                      f"FPS: {reader_state['fps']:5.1f} | "
                      f"Errors: {reader_state['error_count']:4d} | "
                      f"Timeouts: {reader_state['timeout_count']:4d} | "
                      f"Queue: {reader_state['queue_size']} | "
                      f"Subprocess: {'ALIVE' if reader_state['subprocess_alive'] else 'DEAD'}")

                if reader_state['time_since_last_frame'] is not None:
                    print(f"        Time since last frame: {reader_state['time_since_last_frame']:.1f}s")

                last_status_time = now

                # If stalled, show diagnostic info
                if reader_state['thread_state'] == 'stalled':
                    print(f"\n⚠️  STALL DETECTED at {elapsed:.1f}s!")
                    print(f"    Frames successfully read: {reader_state['frame_count']}")
                    print(f"    Errors accumulated: {reader_state['error_count']}")
                    print(f"    Timeouts accumulated: {reader_state['timeout_count']}")
                    print(f"    Queue size: {reader_state['queue_size']}")
                    print()

            # Minimal sleep to prevent CPU spin
            time.sleep(0.001)

        # Final report
        elapsed = time.time() - start_time
        reader_state = depth_reader.get_state()

        print(f"\n{'='*80}")
        print(f"TEST COMPLETE after {elapsed:.1f} seconds")
        print(f"{'='*80}")
        print(f"Total frames captured: {reader_state['frame_count']}")
        print(f"Total errors: {reader_state['error_count']}")
        print(f"Total timeouts: {reader_state['timeout_count']}")
        print(f"Average FPS: {reader_state['fps']:.1f}")
        print(f"Thread state: {reader_state['thread_state']}")
        print(f"Subprocess alive: {reader_state['subprocess_alive']}")
        print(f"Queue final size: {reader_state['queue_size']}")
        print(f"\nCheck /tmp/depth_diagnosis.log for detailed stage-by-stage diagnostics")
        print(f"{'='*80}\n")

        stop_capture_system(rgb_cap, depth_proc, depth_reader)

    except Exception as e:
        print(f"\n✗ Test failed with exception: {e}")
        import traceback
        traceback.print_exc()
        logger.exception("Test failed")

if __name__ == '__main__':
    if len(sys.argv) < 2:
        print("Usage: python3 test_depth_stall_diagnosis.py <path_to_depth_wrapper> [duration_seconds]")
        print("Example: python3 test_depth_stall_diagnosis.py ./depth_wrapper 300")
        sys.exit(1)

    depth_wrapper = sys.argv[1]
    duration = int(sys.argv[2]) if len(sys.argv) > 2 else 300

    run_extended_diagnostic_test(depth_wrapper, duration)
