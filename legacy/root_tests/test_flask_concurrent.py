#!/usr/bin/env python3
"""
Test Flask app startup with concurrent capture integration.
"""
import sys
import os
import time
import signal
import subprocess
from pathlib import Path

def test_concurrent_import():
    """Test that concurrent_capture can be imported."""
    print("[TEST] Importing concurrent_capture module...")
    try:
        from concurrent_capture import ConcurrentCapture, capture_frame
        print("✓ concurrent_capture imported successfully")
        return True
    except Exception as e:
        print(f"✗ Failed to import concurrent_capture: {e}")
        return False


def test_flask_startup():
    """Test Flask app startup (non-blocking with timeout)."""
    print("\n[TEST] Starting Flask app with concurrent capture...")

    # Start Flask app in background
    proc = subprocess.Popen(
        [sys.executable, "app.py"],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        preexec_fn=os.setsid if hasattr(os, 'setsid') else None
    )

    output_lines = []
    start_time = time.time()
    timeout = 15
    ready = False
    error = False

    try:
        # Monitor output for 15 seconds
        while time.time() - start_time < timeout:
            # Non-blocking read
            import select
            try:
                # Read line if available
                if select.select([proc.stdout], [], [], 0)[0]:
                    line = proc.stdout.readline()
                    if line:
                        line = line.strip()
                        output_lines.append(line)
                        print(f"  {line}")

                        if "concurrent RGB+Depth capture initialized" in line:
                            ready = True
                            print("✓ Flask app initialized with concurrent capture!")
                        elif "Using multiprocessing fallback" in line:
                            print("⚠️  Flask app fell back to multiprocessing (concurrent_capture not available)")
                        elif "ERROR" in line.upper() or "FAILED" in line.upper():
                            error = True
                        elif "running on" in line.lower():
                            ready = True
            except:
                pass

            # Check if process is still alive
            if proc.poll() is not None:
                # Process died
                print(f"✗ Flask process died with return code {proc.returncode}")
                error = True
                break

            time.sleep(0.2)

        if ready and not error:
            print("\n✓ Flask startup test PASSED")
            return True
        elif error:
            print("\n✗ Flask startup test FAILED (errors detected)")
            return False
        else:
            print(f"\n⚠️  Flask startup test TIMEOUT (15 seconds)")
            return False

    finally:
        # Kill process group
        try:
            import signal
            if hasattr(os, 'killpg'):
                os.killpg(os.getpgid(proc.pid), signal.SIGTERM)
            else:
                proc.terminate()
            proc.wait(timeout=3)
        except:
            try:
                proc.kill()
            except:
                pass


if __name__ == '__main__':
    print("=" * 70)
    print("Testing Flask Integration with Concurrent Capture")
    print("=" * 70)

    # Test 1: Import
    test1 = test_concurrent_import()

    # Test 2: Flask startup
    test2 = test_flask_startup()

    print("\n" + "=" * 70)
    print("RESULTS:")
    print(f"  Import test: {'PASS' if test1 else 'FAIL'}")
    print(f"  Flask startup: {'PASS' if test2 else 'FAIL'}")
    print("=" * 70)

    sys.exit(0 if (test1 and test2) else 1)
