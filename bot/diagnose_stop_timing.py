#!/usr/bin/env python3
"""
diagnose_stop_timing.py

Root-cause probe for the intermittent "stop doesn't actually stop the
motors" behavior seen while bench-testing move_forward_distance() on
2026-07-04: encoder tick counts logged a clean, consistent trigger every
run, but the physically measured distance sometimes matched (45-48mm
over) and sometimes went wildly long (1.7m, 2m+) for the same 1000mm
request, always "stopping on its own" eventually.

This bypasses ArduinoUnified._send_command() entirely and talks to the
serial port directly through a dedicated background reader thread that
logs every raw line with a timestamp, independent of which command
"expects" a response. That's deliberate: _send_command() only clears
buffered bytes that are ALREADY queued before writing a new command, then
blindly treats the next line it reads as that command's response. If a
stray/delayed line (e.g. from a GET_RPM poll sent moments earlier, during
heavy motor PWM/EMI) is still in flight when stop() writes its command,
_send_command() could read that stale line, see it starts with "OK", and
report success -- without the real stop command ever being confirmed, or
even registered, by the Arduino. A passive background reader sees every
line in true arrival order, so it can't be fooled the same way.

SAFETY: after the primary "stop" is sent, this script fires two redundant
stop commands, then actively monitors GET_RPM for several seconds
afterward. If tick count keeps climbing during that window, it re-sends
stop immediately and logs a CRITICAL warning. BE READY TO CUT POWER
MANUALLY if the robot doesn't stop -- that's exactly the failure mode
this script is trying to catch, on purpose.

Run on the Jetson with the Arduino connected and Flask NOT running:
    python3 bot/diagnose_stop_timing.py [distance_mm]
"""

import sys
import time
import threading

import serial

PORT = "/dev/ttyACM0"
BAUDRATE = 9600
WHEEL_DIAMETER_MM = 67.5
ENCODER_PPR = 10
MM_PER_TICK = 3.14159265 * WHEEL_DIAMETER_MM / ENCODER_PPR  # ~21.21mm/tick
STOP_OVERSHOOT_MM = 80.0
POLL_INTERVAL_S = 0.1
POST_STOP_MONITOR_S = 8.0
POST_STOP_TICK_ALERT_MM = 40.0  # more than ~2 ticks of movement after stop = alarm

transcript = []  # list of (t, 'TX'|'RX', text)
transcript_lock = threading.Lock()
latest_ticks = {"count": None, "t": None}
stop_reader = threading.Event()


def log(direction, text):
    t = time.monotonic()
    with transcript_lock:
        transcript.append((t, direction, text))
    print(f"[{t:9.3f}] {direction:>3} {text}", flush=True)


def reader_thread(ser):
    """Continuously read raw lines and log them, independent of any
    command/response pairing. This is the ground truth."""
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
                    latest_ticks["t"] = time.monotonic()
            except ValueError:
                pass


def send(ser, command):
    log("TX", command)
    ser.write(f"{command}\n".encode("utf-8"))
    ser.flush()


def get_latest_ticks():
    with transcript_lock:
        return latest_ticks["count"], latest_ticks["t"]


def main():
    distance_mm = float(sys.argv[1]) if len(sys.argv) > 1 else 1000.0
    effective_target_mm = max(distance_mm - STOP_OVERSHOOT_MM, 0.0)

    print(f"=== Diagnostic run: target={distance_mm:.0f}mm, "
          f"effective (compensated) trigger={effective_target_mm:.0f}mm ===")
    print("BE READY TO CUT POWER MANUALLY if the robot doesn't stop.\n")

    ser = serial.Serial(port=PORT, baudrate=BAUDRATE, timeout=0.3)
    time.sleep(2.0)  # allow Arduino reset from DTR toggle to complete

    reader = threading.Thread(target=reader_thread, args=(ser,), daemon=True)
    reader.start()

    time.sleep(1.0)  # let the reader thread drain startup lines (READY / FIRMWARE_VERSION)

    send(ser, "RESET_DISTANCE")
    time.sleep(0.3)

    send(ser, "move_forward_normal")

    start = time.monotonic()
    ticks = 0
    while True:
        if time.monotonic() - start > 30.0:
            log("TX", "[safety timeout 30s reached]")
            break
        send(ser, "GET_RPM")
        time.sleep(POLL_INTERVAL_S)
        count, _ = get_latest_ticks()
        if count is not None:
            ticks = count
        traveled = ticks * MM_PER_TICK
        if traveled >= effective_target_mm:
            break

    stop_sent_at = time.monotonic()
    send(ser, "stop")
    time.sleep(0.05)
    send(ser, "stop")  # redundant, in case the first is lost/corrupted
    time.sleep(0.05)
    send(ser, "stop")  # redundant

    ticks_at_stop = ticks
    print(f"\n--- Sent stop at t={stop_sent_at - start:.2f}s, "
          f"{ticks_at_stop} ticks ({ticks_at_stop * MM_PER_TICK:.0f}mm logged) ---")
    print(f"--- Monitoring for {POST_STOP_MONITOR_S:.0f}s to see if ticks keep climbing "
          f"after stop (that would mean the robot is still moving) ---\n")

    monitor_start = time.monotonic()
    last_alert_ticks = ticks_at_stop
    while time.monotonic() - monitor_start < POST_STOP_MONITOR_S:
        send(ser, "GET_RPM")
        time.sleep(POLL_INTERVAL_S)
        count, _ = get_latest_ticks()
        if count is not None:
            ticks = count
        moved_since_stop = (ticks - ticks_at_stop) * MM_PER_TICK
        if moved_since_stop > POST_STOP_TICK_ALERT_MM and ticks > last_alert_ticks:
            print(f"  !!! CRITICAL: moved {moved_since_stop:.0f}mm AFTER stop was sent "
                  f"-- robot is still moving. Re-sending stop. !!!")
            send(ser, "stop")
            last_alert_ticks = ticks

    final_moved_since_stop = (ticks - ticks_at_stop) * MM_PER_TICK
    print("\n=== Result ===")
    print(f"Ticks at moment stop was sent: {ticks_at_stop} ({ticks_at_stop * MM_PER_TICK:.0f}mm)")
    print(f"Ticks {POST_STOP_MONITOR_S:.0f}s later:        {ticks} ({ticks * MM_PER_TICK:.0f}mm)")
    print(f"Movement AFTER stop command:  {final_moved_since_stop:.0f}mm")
    if final_moved_since_stop > POST_STOP_TICK_ALERT_MM:
        print("=> Confirms the robot kept moving after 'stop' was sent -- "
              "a real stop-command failure, not mechanical coast.")
    else:
        print("=> Stop was clean this run -- ticks plateaued right after 'stop'.")

    stop_reader.set()
    time.sleep(0.5)
    ser.close()

    print(f"\nFull raw transcript has {len(transcript)} TX/RX lines, printed above with timestamps.")


if __name__ == "__main__":
    main()
