#!/usr/bin/env python3
"""
probe_turn_pulse.py

Follow-up to a PAN_CENTER live-test finding: a 0.3s turn_*_fast pulse fired
during a full autonomy run produced confusing, hard-to-characterize motion
("wrong direction, then backward drift"). Manual control turns (held for as
long as the UI button is pressed) work correctly and go through the exact
same underlying MotorController.turn_left_fast()/turn_right_fast() calls
PAN_CENTER now uses, so the wiring/direction mapping itself isn't in
question. What's untested is what a single SHORT, FIXED-duration burst
actually looks like in isolation -- PAN_CENTER's whole design depends on
being able to fire small, controlled increments and get clean rotation,
not a transient lurch before the front/rear axles settle into steady-state
counter-rotation.

This fires exactly ONE turn pulse (direction + duration configurable) with
nothing else happening around it (no camera inference, no depth reads),
so the actual motion of a single burst can be observed cleanly.

SAFETY: run this with the robot on jackstands (no ground contact) so a
turn that's larger or messier than expected can't cause any real travel.

Run on the Jetson with the Arduino connected and Flask NOT running:
    python3 bot/probe_turn_pulse.py <left|right> <duration_s>
"""

import sys
import time

import serial

PORT = "/dev/ttyACM0"
BAUDRATE = 9600


def send(ser, command):
    print(f"TX {command}", flush=True)
    ser.write(f"{command}\n".encode())
    ser.flush()
    time.sleep(0.05)
    if ser.in_waiting:
        print(f"RX {ser.readline().decode(errors='ignore').strip()}", flush=True)


def main():
    direction = sys.argv[1] if len(sys.argv) > 1 else "right"
    duration = float(sys.argv[2]) if len(sys.argv) > 2 else 0.3

    if direction not in ("left", "right"):
        print(f"direction must be 'left' or 'right', got {direction!r}")
        return

    ser = serial.Serial(port=PORT, baudrate=BAUDRATE, timeout=0.3)
    time.sleep(2.0)  # allow Arduino reset from DTR toggle to complete
    ser.reset_input_buffer()

    cmd = "turn_left_fast" if direction == "left" else "turn_right_fast"
    print(f"\n=== Firing a single {duration:.2f}s {direction} turn pulse (fast speed) ===")
    print("WATCH THE ROBOT NOW.\n")

    send(ser, cmd)
    time.sleep(duration)
    send(ser, "stop")
    time.sleep(0.05)
    send(ser, "stop")

    print("\n=== Pulse complete. What did you observe? ===")
    ser.close()


if __name__ == "__main__":
    main()
