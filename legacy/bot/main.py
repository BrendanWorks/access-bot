"""Main porch-patrol loop. Phase A — Static Guard.

Captures frames, sends to Modal for reasoning, executes actions per decision.
Run with: python -m bot.main
"""

from __future__ import annotations

import json
import os
import signal
import sys
import time
from datetime import datetime

from dotenv import load_dotenv

from .audio import Audio
from .camera import Camera
from .client import InferenceResult, ModalClient
from .lights import Lights, RED
from .motors import Motors
from .notifier import Notifier
from .safety import EStop, Watchdog
from .servos import PanTilt


def main():
    # Load environment variables from .env file (safe for systemd)
    # Search from: current directory, then project root (parent of bot/)
    from pathlib import Path
    search_paths = [
        Path.cwd() / ".env",
        Path(__file__).parent.parent / ".env",  # project root
    ]
    env_file = None
    for path in search_paths:
        if path.exists():
            env_file = path
            break

    if env_file:
        load_dotenv(env_file, override=True)
    else:
        load_dotenv(override=True)  # Fallback: let load_dotenv search automatically

    # Import CONFIG after loading environment variables
    from .config import CONFIG

    os.makedirs(CONFIG.log_dir, exist_ok=True)
    log_path = os.path.join(CONFIG.log_dir, f"run-{datetime.now():%Y%m%d-%H%M%S}.jsonl")

    camera = Camera()
    motors = Motors()
    pantilt = PanTilt()
    lights = Lights()
    audio = Audio()
    notifier = Notifier()
    client = ModalClient()
    estop = EStop()
    watchdog = Watchdog()

    last_classification = "NORMAL"
    consecutive_threats = 0

    def shutdown(*_):
        print("\nShutting down...")
        motors.stop()
        motors.cleanup()
        lights.off()
        camera.close()
        sys.exit(0)

    signal.signal(signal.SIGINT, shutdown)
    signal.signal(signal.SIGTERM, shutdown)

    pantilt.center()
    lights.off()
    notifier.info("Porch Patrol online.")
    print(f"Logging to {log_path}")
    print(f"Endpoint: {CONFIG.modal_endpoint_url}")

    with open(log_path, "a") as logf:
        while True:
            if estop.tripped:
                motors.stop()
                lights.off()
                print("E-stop active — looping in safe mode.")
                time.sleep(1.0)
                continue

            if watchdog.expired:
                motors.stop()
                print("Watchdog expired — pausing.")
                time.sleep(1.0)
                watchdog.kick()
                continue

            try:
                jpeg = camera.capture_jpeg()
                t0 = time.time()
                result = client.reason(jpeg)
                rt_ms = (time.time() - t0) * 1000
                watchdog.kick()
            except Exception as e:
                print(f"[loop error] {e}")
                time.sleep(2.0)
                continue

            print(
                f"{datetime.now():%H:%M:%S}  {result.classification:<11s} "
                f"({result.confidence:<6s}) {rt_ms:6.0f}ms  → {result.actions}"
            )

            consecutive_threats = (
                consecutive_threats + 1 if result.classification == "THEFT" else 0
            )

            _execute_actions(result, lights, audio, notifier, motors, consecutive_threats)
            last_classification = result.classification

            logf.write(json.dumps(_log_record(result, rt_ms)) + "\n")
            logf.flush()

            time.sleep(CONFIG.reasoning_interval_sec)


def _execute_actions(
    result: InferenceResult,
    lights: Lights,
    audio: Audio,
    notifier: Notifier,
    motors: Motors,
    consecutive_threats: int,
):
    actions = set(result.actions)

    # Always idle motors in Phase A — this is a static guard.
    motors.stop()

    if "audio_warning" in actions:
        audio.say("warning")
    if "audio_alarm" in actions:
        audio.play_alarm(repeat=2)
    if "strobe_lights" in actions:
        lights.strobe(RED, cycles=8)
    else:
        lights.off()

    # Throttle notifications: only on transitions or sustained threats.
    if "alert_owner" in actions and consecutive_threats in (1, 5, 15):
        if result.classification == "THEFT":
            notifier.alert_theft(result.reasoning)
        elif result.classification == "SUSPICIOUS":
            notifier.alert_suspicious(result.reasoning)


def _log_record(result: InferenceResult, rt_ms: float) -> dict:
    return {
        "ts": datetime.now().isoformat(),
        "classification": result.classification,
        "confidence": result.confidence,
        "reasoning": result.reasoning,
        "actions": result.actions,
        "round_trip_ms": round(rt_ms, 1),
        "model_latency_ms": result.latency_ms,
    }


if __name__ == "__main__":
    main()
