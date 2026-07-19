# legacy/ — quarantined code, do not delete yet

Everything in here is code the live robot no longer uses, verified by import
tracing on July 18 2026 (see MAP.md at repo root). It is quarantined rather
than deleted so a Jetson-side check can happen first.

## Before deleting any of this, on the Jetson run:

```bash
systemctl status porch-patrol   # must be inactive/not-found
```

`legacy/systemd/porch-patrol.service` launches `python3 -m bot.main` (the
generation-1 entry point, now at `legacy/bot/main.py`). If that service is
still installed and enabled on the Jetson, re-point or disable it BEFORE
deleting this directory. Also grep the Jetson's crontab and any shell
profiles for `bot.main`, `robot_control.py`, or paths into this directory.

## What's in here

- `bot/` — the generation-1 "porch patrol" stack (`main.py`, audio, motors,
  lights, safety, notifier, client, camera, servos, imu, retrieval) plus
  orphaned modules from later experiments (`camera_process`, `depth_process`,
  `rgb_camera_process`, `serial_motor_servo_controller`,
  `dual_frame_inference_client`, `arduino_servo_bridge`) and old module tests.
- `scripts/` — gen-1 hardware test scripts and the June 5 v2-prompt batch
  experiments.
- `root_tests/` — one-off debugging scripts from May–June 2026 (depth stall,
  MolmoPoint, reticle, Flask polling, etc.). The API-hitting ones
  (`test_flask_concurrent.py`, `test_retrieve_api.py`) still work from here
  since they talk to the Flask server over HTTP.
- Root files — `robot_control.py` (old controller, replaced by
  `bot/robot_controller.py`), old camera one-offs, demo sim, AprilTag
  generator, and their verify scripts.

Imports inside this directory are broken by design (paths moved). If you
resurrect something, fix its imports; don't move it back wholesale.
