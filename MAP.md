# Repo map — what is live and what is not

Traced by import analysis on July 18 2026. If you change what imports what,
update this file.

## Live system (AccessBot, generation 2)

The robot runs the Flask app on the Jetson:

```
python3 -u control_ui.py        # -u matters: unbuffered logs
```

- `control_ui.py` — Flask app, all HTTP endpoints, the main entry point.
- `concurrent_capture.py` — RGB + depth capture; spawns the compiled
  `depth_wrapper` C++ binary as a subprocess and watchdogs it.
- `dummy_data.py` — imported by control_ui (template fallback data).
- `run_autonomy.py`, `scripts/run_autonomy_with_video.py` — headless
  autonomy entry points.
- `bot/` live modules: `autonomy`, `robot_controller`, `motor_controller`,
  `arduino_unified`, `servo_controller`, `grasp_executor`,
  `inference_client`, `depth_camera`, `depth_camera_orbbecsdk`,
  `video_recorder`, `voice_commands`, `config`.
- `bot/` diagnostics (Jetson-run, keep): `depth_test.py`,
  `diagnose_stop_timing.py`, `encoder_distance_test.py`,
  `isolate_stuck_motor.py`, `probe_turn_pulse.py`.
- `modal_app/` — Modal inference endpoints (MolmoPoint, Molmo2-ER,
  classifier, prompts).
- `templates/`, `static/` — Flask UI.
- `depth_wrapper.cpp` + `build_depth_wrapper.sh`, `rebuild_*.sh`,
  `debug_depth_build.sh` — the depth wrapper build chain. Keep.
- `arduino_servo_firmware/`, `bot/m2_motor_controller/` — firmware.

Hardware facts that the code's naming will lie to you about are in the
July 18 2026 handoff: pan and claw are ONE servo, the claw bottoms out
near 60°, the encoder cannot witness a stop, cv2 buffers frames.

## Not verified either way (left in place, investigate before touching)

- `backend/molmo_7b_d_final.py` — possibly the deploy source for a live
  Modal endpoint. Do not move or delete until checked against what is
  deployed on Modal.
- `ui/` — old dropped-objects HTML UI; probably dead, unverified.
- Root shell scripts (`start_app.sh`, `restart.sh`, `deploy_to_jetson.sh`,
  `run_demo.sh`, `run_diagnostics.sh`, `diagnose_flask.sh`,
  `deploy_and_test.sh`, `analyze_stall_results.sh`,
  `test_motor_endpoints.sh`) — may be referenced by muscle memory or
  Jetson-side aliases; left at root.

## Quarantined

- `legacy/` — the generation-1 porch-patrol stack, orphaned modules, and
  one-off debug scripts. Zero live importers, verified. Read
  `legacy/README.md` before deleting anything, especially the systemd note.

## Docs

- Root: README, HARDWARE, FIRMWARE, AUTONOMY_README, BACKLOG, DECISIONS.
- `docs/guides/` — timeless how-to references.
- `docs/archive/` — session-dated handoffs and status snapshots.
