# AccessBot — Project Context

**Last updated:** November 30 2026 (Modal app roles, grip and status
corrected against the code; see TECH_DEBT.md items 4, 21-23). If you are a future Claude session: read
`MAP.md` (what is live vs. legacy) and `TECH_DEBT.md` (what needs doing and
in what order) before touching anything. Those two files are maintained;
prefer them over any older handoff doc.

## What this is

AccessBot: a low-cost robot ($647.43 in parts, excluding tax and shipping;
see HARDWARE.md)
that finds and picks up dropped objects for
people who can't bend down. Jetson Orin Nano + Orbbec Astra Pro depth
camera + Arduino Mega drivetrain/servo. Inference (MolmoPoint detection,
Molmo2-ER scene checks) runs on Modal. Molmo2-ER does not navigate:
navigation is MolmoPoint's point, depth distance and wheel encoders.
As of July 18 2026 the full IDLE→SCAN→APPROACH→ALIGN→GRASP→RETREAT→DROP→IDLE sequence works end-to-end
on hardware, with POV video recording, for an object roughly straight
ahead. PAN_CENTER (off-center objects) is experimental, ALIGN is a no-op,
and the Molmo2-ER GO/NO_GO result is logged but bypassed. Tag
`golden-runs-2026-07-18` marks the last robot-verified commit.

## How to run it

```bash
# On the Jetson (the only real entry point):
python3 -u control_ui.py          # -u matters: unbuffered logs
# UI at http://<jetson-ip>:5002

# Headless autonomy:
python3 run_autonomy.py

# On the Mac (no hardware): only the test suite runs
make test
```

Do NOT run `robot_control.py`, `app.py`, or `python3 -m bot.main` — those
are the dead generation-1 entry points, quarantined in `legacy/`. If an
old doc tells you to run them, the doc is stale.

## Hardware truths the code's naming will lie to you about

These cost hours to discover. Trust them over what identifiers imply.

1. **Pan and claw are the SAME physical servo.** There is no pan servo.
   Any `move_servo(pan_angle)` call OPENS THE CLAW. Panning is done by
   driving the wheels (PAN_CENTER state). This caused the July 18
   grasp-retry bug (retry "panned" and dropped the held object).
2. **Grip fails from power, not from too little squeeze.** 0 = open,
   180 = max. The servo shares the LM2596 5V rail (fed by the 4S
   14.8V LiPo) with the Jetson and Astra Pro. The drive motors are on
   their own separate pack, not this rail. High close angles draw stall
   current, brown out the rail, and the claw lets go (seen at 65 and 80). `GRASP_CLAW_ANGLE` is 30,
   which held through ~12m of driving on July 25. If grip fails, go DOWN,
   not up. Real fix: a separate servo regulator. See the comment above
   `GRASP_CLAW_ANGLE` in `bot/robot_controller.py`.
3. **The encoder cannot witness a stop** (ticks freeze while still
   rolling) and **the motor driver routinely ignores the first stop
   command** (stops are resent). DROP is camera-gated for this reason.
4. **cv2.VideoCapture buffers frames.** Sample slower than ~30fps and you
   get seconds-old frames. Drain the buffer before any motion check.
5. Molmo2-ER returns false `NO_GO (path_blocked)` on clear floors (known
   false positive, 10 of 10 trials on December 2 2026; autonomy proceeds
   anyway). MolmoPoint misses ~1 in 3 SEARCH calls on a clear scene; SCAN retries 3x, manual search doesn't.

## Modal apps

Four apps are deployed (seen in `modal app list` July 18 2026). Roles as
of November 30 2026, from the code:

- `porch-patrol-inference`: LIVE. MolmoPoint (`allenai/MolmoPoint-8B`),
  the detection endpoint. Name looks legacy; it is not. Source:
  `modal_app/inference.py`.
- `molmo2-er-grasp-reasoning-v2`: LIVE. Molmo2-ER, every VQA call from
  `bot/grasp_executor.py`. Source: `modal_app/molmo2_er.py`.
- `molmo2-er-grasp-reasoning` (v1): nothing calls it on branch
  `claude/public-prep` (the warm-up moved to v2). Source not in repo.
  Stop it once that branch is verified on the robot. TECH_DEBT.md item 4.
- `molmo-7b-d-api`: Molmo-7B-D, NOT MolmoPoint. No live code path calls
  it. Source: `backend/molmo_7b_d_final.py`. TECH_DEBT.md item 21.

Don't stop any of them until its TECH_DEBT item has been checked on the
robot. Never stop the two LIVE apps.

## Jetson access

See the `jetson_connection` memory for current IP and SSH details. They
are deliberately not in this repo (`docs/guides/` has none; old addresses
in `docs/archive/` were replaced with `<jetson-ip>`). The IP has changed
over time, so ping before assuming. Run Flask with
`python3 -u`. Modal URLs and the proxy token come from `.env` (see
`.env.example`, loaded by `bot/endpoints.py`). No curl on the Jetson. `pkill` self-matches over SSH.

## Rules for changes

- Changes to robot behavior are verified ON THE ROBOT before being called
  done. If the Jetson is unreachable, say so and stop short of claiming a
  fix works.
- `legacy/` is quarantined dead code. Read `legacy/README.md` before
  deleting anything in it (there is a systemd precondition).
- Don't refactor `control_ui.py` (1,737 lines, works, verified) until
  there is test coverage for the logic being moved (TECH_DEBT.md item 8).
- Keep MAP.md and TECH_DEBT.md updated when the facts change. They are the
  files the next session reads first.
