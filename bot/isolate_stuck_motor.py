#!/usr/bin/env python3
"""
isolate_stuck_motor.py

Follow-up to diagnose_stop_timing.py's confirmed result: on a run where
"stop" was sent, acknowledged immediately, and the rear-left wheel's
encoder showed ZERO rotation for 8 full seconds afterward, the robot
still physically traveled 3.46m. Since stop_Stop() (in
m2_motor_servo_controller.ino) sets all four motor PWM pins to zero in
the same synchronous call that produced that acknowledgment, and
rear-left demonstrably obeyed, the extra travel can only be explained by
one of the other three motors (front-left, front-right, rear-right) not
actually disengaging. Those three aren't instrumented, so this can't be
diagnosed from tick data -- it needs eyes/hands on the wheels.

This sends the shortest practical drive pulse (slow speed, ~0.4s) instead
of a distance-based drive, then stops (with redundant stop commands) and
holds for 10 seconds so each of the 4 wheels can be watched/touched
individually to see which one(s) keep turning.

SAFETY: the same fault that caused the 3.46m runaway could recur on any
pulse regardless of duration. Confirm clear space and readiness to cut
power before running.

Run on the Jetson with the Arduino connected and Flask NOT running:
    python3 bot/isolate_stuck_motor.py
"""

import sys
import time
import threading

import serial

PORT = "/dev/ttyACM0"
BAUDRATE = 9600
WHEEL_DIAMETER_MM = 67.5
ENCODER_PPR = 10
MM_PER_TICK = 3.14159265 * WHEEL_DIAMETER_MM / ENCODER_PPR

DRIVE_PULSE_S = 0.4
POST_STOP_MONITOR_S = 10.0
DEFAULT_TARGET_TICKS = 20
DRIVE_TIMEOUT_S = 15.0

transcript_lock = threading.Lock()
latest_ticks = {"count": None}
stop_reader = threading.Event()


def log(direction, text):
    t = time.monotonic()
    print(f"[{t:9.3f}] {direction:>3} {text}", flush=True)


def reader_thread(ser):
    while not stop_reader.is_set():
        try:
            line = ser.readline().decode("utf-8", errors="ignore").strip()
        except serial.SerialException as e:
            log("RX", f"[reader error: {e}]")
            break
        if not line:
            continue
        log("RX", line)
        if line.startswith("OK:RPM_COUNT:"):
            try:
                count = int(line.rsplit(":", 1)[1])
                with transcript_lock:
                    latest_ticks["count"] = count
            except ValueError:
                pass


def send(ser, command):
    log("TX", command)
    ser.write(f"{command}\n".encode("utf-8"))
    ser.flush()


def get_ticks():
    with transcript_lock:
        return latest_ticks["count"]


def main():
    drive_command = sys.argv[1] if len(sys.argv) > 1 else "move_forward_normal"
    target_ticks = int(sys.argv[2]) if len(sys.argv) > 2 else DEFAULT_TARGET_TICKS

    ser = serial.Serial(port=PORT, baudrate=BAUDRATE, timeout=0.3)
    time.sleep(2.0)  # allow Arduino reset from DTR toggle to complete

    reader = threading.Thread(target=reader_thread, args=(ser,), daemon=True)
    reader.start()
    time.sleep(1.0)  # drain startup lines

    send(ser, "RESET_DISTANCE")
    time.sleep(0.3)

    print(f"\n=== Driving with '{drive_command}' until rear-left hits "
          f"{target_ticks} pulses, then stopping ===")
    print("WATCH ALL FOUR WHEELS as soon as 'stop' is sent below.\n")

    send(ser, drive_command)

    drive_start = time.monotonic()
    ticks = 0
    while ticks < target_ticks:
        if time.monotonic() - drive_start > DRIVE_TIMEOUT_S:
            print(f"  !!! Safety timeout ({DRIVE_TIMEOUT_S:.0f}s) reached before "
                  f"{target_ticks} pulses -- stopping anyway. !!!")
            break
        send(ser, "GET_RPM")
        time.sleep(0.1)
        ticks = get_ticks() or 0

    send(ser, "stop")
    time.sleep(0.05)
    send(ser, "stop")
    time.sleep(0.05)
    send(ser, "stop")

    ticks_at_stop = get_ticks() or 0
    print(f"\n--- stop sent. Rear-left ticks at stop: {ticks_at_stop} "
          f"({ticks_at_stop * MM_PER_TICK:.0f}mm) ---")
    print(f"--- CHECK EACH WHEEL NOW (front-left, front-right, rear-left, rear-right) "
          f"for {POST_STOP_MONITOR_S:.0f}s: is any of them still turning? ---\n")

    monitor_start = time.monotonic()
    while time.monotonic() - monitor_start < POST_STOP_MONITOR_S:
        send(ser, "GET_RPM")
        time.sleep(0.5)
        remaining = POST_STOP_MONITOR_S - (time.monotonic() - monitor_start)
        if remaining > 0:
            print(f"    ...{remaining:.0f}s left to check the wheels...")

    ticks_final = get_ticks() or 0
    moved_since_stop = (ticks_final - ticks_at_stop) * MM_PER_TICK
    print(f"\n=== Rear-left encoder: {ticks_at_stop} -> {ticks_final} ticks "
          f"({moved_since_stop:.0f}mm after stop) ===")
    print("Rear-left is instrumented and was already confirmed clean once -- "
          "the important data point here is what YOU observed on the other "
          "three wheels just now.")

    stop_reader.set()
    time.sleep(0.5)
    ser.close()


if __name__ == "__main__":
    main()
