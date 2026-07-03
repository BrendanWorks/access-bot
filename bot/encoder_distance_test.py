#!/usr/bin/env python3
"""
encoder_distance_test.py

End-to-end encoder calibration check: drive forward at the APPROACH baseline
speed, poll the rear-left wheel encoder's raw tick count every 100ms, and
stop once the tick-derived distance hits 1000mm. Physically measure how far
the robot actually moved and compare against the logged distance.

Run this on the Jetson, with the Arduino connected and Flask NOT running
(only one process can hold the serial port at a time):
    python3 bot/encoder_distance_test.py
"""

import os
import sys
import time
import math

# Make the repo root importable regardless of the cwd this is invoked from.
THIS_DIR = os.path.dirname(os.path.abspath(__file__))
REPO_ROOT = os.path.dirname(THIS_DIR)
if REPO_ROOT not in sys.path:
    sys.path.insert(0, REPO_ROOT)

from bot.arduino_unified import ArduinoUnified  # noqa: E402

# Must match bot/m2_motor_controller/.../m2_motor_servo_controller.ino (v4.2+)
WHEEL_DIAMETER_MM = 67.5
ENCODER_PPR = 10  # corrected from 20 after first bench test measured 2x the calculated distance
MM_PER_TICK = math.pi * WHEEL_DIAMETER_MM / ENCODER_PPR  # ~21.21mm/tick

TARGET_DISTANCE_MM = 1000
POLL_INTERVAL_S = 0.1
MAX_RUN_TIME_S = 30.0  # safety cutoff in case the encoder or motor stalls


def get_tick_count(arduino: ArduinoUnified) -> int:
    """Send GET_RPM and parse the raw pulse count out of 'OK:RPM_COUNT:<n>'."""
    response = arduino._send_command("GET_RPM")
    if not response or not response.startswith("OK:RPM_COUNT:"):
        print(f"[encoder_test] WARNING: bad GET_RPM response: {response!r}")
        return None
    return int(response.rsplit(":", 1)[1])


def main():
    print(f"[encoder_test] mm/tick = {MM_PER_TICK:.2f} "
          f"(wheel={WHEEL_DIAMETER_MM}mm, {ENCODER_PPR} PPR)")
    print(f"[encoder_test] target distance = {TARGET_DISTANCE_MM}mm")

    print("[encoder_test] Connecting to Arduino...")
    arduino = ArduinoUnified()

    try:
        print("[encoder_test] Resetting tick counter...")
        reset_response = arduino._send_command("RESET_DISTANCE")
        print(f"[encoder_test]   {reset_response}")

        print("[encoder_test] Driving forward (normal speed, ~180mm/s baseline)...")
        if not arduino.move_forward():
            print("[encoder_test] ERROR: move_forward command failed, aborting.")
            return

        start_time = time.time()
        distance_mm = 0.0
        ticks = 0

        while distance_mm < TARGET_DISTANCE_MM:
            elapsed = time.time() - start_time

            if elapsed > MAX_RUN_TIME_S:
                print(f"[encoder_test] WARNING: hit {MAX_RUN_TIME_S}s safety cutoff "
                      f"before reaching {TARGET_DISTANCE_MM}mm — stopping.")
                break

            reading = get_tick_count(arduino)
            if reading is not None:
                ticks = reading
                distance_mm = ticks * MM_PER_TICK

            print(f"[encoder_test] t={elapsed:5.1f}s  ticks={ticks:5d}  "
                  f"distance={distance_mm:7.1f}mm")

            time.sleep(POLL_INTERVAL_S)

        elapsed_total = time.time() - start_time

    finally:
        print("[encoder_test] Stopping motors...")
        arduino.stop()

    print("\n--- Result ---")
    print(f"Final tick count: {ticks}")
    print(f"Calculated distance: {distance_mm:.1f}mm ({distance_mm / 1000:.3f}m)")
    print(f"Elapsed time: {elapsed_total:.1f}s")
    print("Now physically measure the actual distance traveled and compare.")

    arduino.close()


if __name__ == "__main__":
    main()
