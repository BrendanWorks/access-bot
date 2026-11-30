# Repo map — what is live and what is not

Traced by import analysis on July 18 2026. Corrected November 30 2026
against the code (Modal app roles below). If you change what imports what,
update this file. For what needs doing (prioritized, with verification
steps), see TECH_DEBT.md.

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
  `inference_client`, `endpoints` (Modal URLs and proxy-auth headers
  from `.env`), `depth_camera`, `depth_camera_orbbecsdk`,
  `video_recorder`, `voice_commands`, `config`.
- `bot/` diagnostics (Jetson-run, keep): `depth_test.py`,
  `diagnose_stop_timing.py`, `encoder_distance_test.py`,
  `isolate_stuck_motor.py`, `probe_turn_pulse.py`.
- `modal_app/` + `backend/`: Modal deploy sources. Four apps were seen
  deployed in `modal app list` on July 18 2026. Their roles, corrected
  against the code on November 30 2026:
  - `porch-patrol-inference` (source `modal_app/inference.py`): LIVE.
    This is MolmoPoint (`allenai/MolmoPoint-8B`, A100-40GB), exposed as
    `dropped_object_endpoint`. Every detection goes through it, via
    `bot/grasp_executor.py:26`. The current source defines only that one
    endpoint; `classifier.py` is not imported by it (the gen-1 parser is
    covered by `tests/test_classifier.py` and nothing else). If the
    deployed app still serves porch/classifier endpoints, they came from
    an older deploy. The app name looks legacy but the app is not.
  - `molmo2-er-grasp-reasoning-v2` (source `modal_app/molmo2_er.py`):
    LIVE. Molmo2-ER (code loads `allenai/Molmo2-ER-4B`, which Hugging
    Face now redirects to `allenai/Molmo2-ER`). Called by
    `bot/grasp_executor.py:27` for every VQA question, from both the
    autonomy run and the UI's manual SEARCH.
  - `molmo2-er-grasp-reasoning` (v1): only called by the startup
    warm-up in `control_ui.py:341`. Its source is NOT in this repo. The
    warm-up therefore heats v1 while the pipeline uses v2, so it does not
    shorten the first real call. See TECH_DEBT.md item 4.
  - `molmo-7b-d-api` (source `backend/molmo_7b_d_final.py`): NOT
    MolmoPoint, despite what earlier notes said. It serves
    `allenai/Molmo-7B-D-0924` as a classifier. Its only caller is
    `DroppedObjectClient.classify_and_grasp()` in
    `bot/inference_client.py` (via `MOLMO_CLASSIFIER_ENDPOINT`), and no
    live entry point calls that method. See TECH_DEBT.md item 21.
  Don't stop any of these until the item that covers it has been checked
  on the robot.
  The account also carries ~12 other deployed apps from the WCAG/happypdf
  projects plus June 19-23 olmocr/alt-text experiments; those belong to
  other repos and are out of scope here.
- `templates/`, `static/` — Flask UI.
- `depth_wrapper.cpp` + `build_depth_wrapper.sh`, `rebuild_*.sh`,
  `debug_depth_build.sh` — the depth wrapper build chain. Keep.
- `arduino_servo_firmware/`, `bot/m2_motor_controller/` — firmware.

Hardware facts that the code's naming will lie to you about are in the
July 18 2026 handoff: pan and claw are ONE servo, the claw bottoms out
near 60°, the encoder cannot witness a stop, cv2 buffers frames.

## Not verified either way (left in place, investigate before touching)

- `backend/molmo_7b_d_final.py`: deploy source for the `molmo-7b-d-api`
  Modal app (Molmo-7B-D, not MolmoPoint). No live code path calls that
  app (see above). Leave it in place until TECH_DEBT.md item 21 is done.
- `bot/inference_client.py`: imported live, but only for
  `DroppedObjectClient`, which `control_ui.py` and `run_autonomy.py`
  construct and never call. It holds the dead AprilTag, Molmo-7B-D and
  Claude-fallback pipeline, and its top-level `import anthropic` makes the
  `anthropic` package a boot dependency. See TECH_DEBT.md item 21.
- Root shell scripts still present: `deploy_to_jetson.sh`,
  `run_diagnostics.sh`, `test_motor_endpoints.sh` (curls the live motor
  endpoints), plus the depth-wrapper build scripts. Scripts that launched
  the long-deleted `app.py` or gen-1 code (`start_app.sh`, `restart.sh`,
  `deploy_and_test.sh`, `diagnose_flask.sh`, `run_demo.sh`,
  `analyze_stall_results.sh`) and the gen-1 `Makefile` moved to `legacy/`.
  The root `Makefile` is now a minimal replacement (`make test`).

## Quarantined

- `legacy/` — the generation-1 porch-patrol stack, orphaned modules,
  one-off debug scripts, the old dropped-objects web UI (`legacy/ui/`),
  and the AprilTag assets (`legacy/data/apriltags/`, used only by gen-1
  code). Zero live importers, verified. Read `legacy/README.md` before
  deleting anything, especially the systemd note.

## Docs

- Root: README, HARDWARE, FIRMWARE, AUTONOMY_README, BACKLOG, DECISIONS.
- `docs/guides/`: how-to references. Caution: `JETSON_SETUP.md` and
  `DEPLOYMENT.md` still describe the gen-1 setup (`~/porch-patrol`,
  systemd `porch-patrol` unit, `PORCH_ENDPOINT_URL`). The README's setup
  section is current.
- `docs/archive/` — session-dated handoffs and status snapshots.
