# AccessBot — Project Context

**Last updated:** July 18 2026. If you are a future Claude session: read
`MAP.md` (what is live vs. legacy) and `TECH_DEBT.md` (what needs doing and
in what order) before touching anything. Those two files are maintained;
prefer them over any older handoff doc.

## What this is

AccessBot: a ~$1,000 robot that finds and picks up dropped objects for
people who can't bend down. Jetson Orin Nano + Orbbec Astra Pro depth
camera + Arduino Mega drivetrain/servo. Inference (MolmoPoint detection,
Molmo2-ER grasp reasoning) runs on Modal. As of July 18 2026 the full
IDLE→SCAN→APPROACH→ALIGN→GRASP→RETREAT→DROP→IDLE sequence works end-to-end
on hardware, with POV video recording. Tag `golden-runs-2026-07-18` marks
the last robot-verified commit.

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
2. **The claw bottoms out mechanically near 60°.** Angles above ~60 change
   stall force, not position. 0 = open, 180 = max squeeze. Don't tune
   grip angle in the 100–180 range expecting visible movement.
3. **The encoder cannot witness a stop** (ticks freeze while still
   rolling) and **the motor driver routinely ignores the first stop
   command** (stops are resent). DROP is camera-gated for this reason.
4. **cv2.VideoCapture buffers frames.** Sample slower than ~30fps and you
   get seconds-old frames. Drain the buffer before any motion check.
5. Molmo2-ER returns false `NO_GO (path_blocked)` on clear floors (known
   false positive, autonomy proceeds anyway). MolmoPoint misses ~1 in 3
   SEARCH calls on a clear scene; SCAN retries 3x, manual search doesn't.

## Modal dependencies — never stop these four apps

Verified July 18 2026 via `modal app list` + the robot's `.env`:

- `porch-patrol-inference` — dropped-object endpoint (name looks legacy;
  it is LIVE). Source: `modal_app/inference.py`.
- `molmo-7b-d-api` — MolmoPoint. Source: `backend/molmo_7b_d_final.py`.
- `molmo2-er-grasp-reasoning` (v1) — called by `control_ui.py`.
- `molmo2-er-grasp-reasoning-v2` — called by `bot/grasp_executor.py`.

The v1/v2 split is tech debt (TECH_DEBT.md item 4) but consolidation needs
robot verification first.

## Jetson access

See the `jetson_connection` memory / `docs/guides/` for current IP and SSH
details (IP has changed over time — ping before assuming). Run Flask with
`python3 -u`. No curl on the Jetson. `pkill` self-matches over SSH.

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
