# Handoff — July 25 2026: robot session, guards and grip calibration

First session with the robot since the July 18 repo cleanup. Five commits,
all deployed to the Jetson and verified live. Four autonomy runs on the
floor. The headline is not any of the code: it is that **the servo was
observed relaxing its grip with no command sent to it**, which moves the
grip-reliability blocker from software to the power rail.

HEAD at write time: `f0d8e72`. The Jetson at 10.0.0.193 is on the same
commit with `control_ui.py` running.

---

## What closed today

**P0 item 1, Jetson sync.** The Jetson was still on `9b3b355` and had never
pulled the July 18 cleanup. Pulled and verified: systemd unit inactive, no
gen-1 crontab entries, nothing live imports `legacy/`, every live file
compiles, and `control_ui.py` boots on the reorganized tree with depth at
28fps and zero errors. Then a full SEARCH to autonomy run on the floor.
Deleting `legacy/` is now unblocked.

**P0 item 3, the CSV logger.** Worse than the noisy kwarg it was filed as:
`bot/autonomy.py` passed eight arguments `log_grasp_result_to_csv()` never
declared, so it raised before writing anything and **no grasp had ever been
logged**. Signature now matches the caller, the scan-derived fields have
columns, and the path is repo-relative. Verified live, rows written.

**Item 18, concurrent autonomy runs.** See below; this one explains a lot
of previously confusing floor behavior.

**The retry that was destroying good grasps.** See below.

**Claw angle calibrated to 65**, down from 180.

---

## The three findings that matter

### 1. Three state machines were driving the robot at once

`/api/autonomy/start` runs the whole sequence inside the request handler, so
the POST does not return until the run ends and the UI looks dead. That drew
three clicks in 28 seconds, and each one built its own `AutonomyStateMachine`
on its own Flask thread. The log shows three "Stored depth at scan" values
and a RETREAT interleaved with an APPROACH. On the floor that read as drive
forward, past the bottle, reverse, forward again, home.

It was also a safety hole: each start overwrote `global_sm`, which emergency
stop and the voice handler hold, so E-STOP could only reach the newest
machine while the others kept driving.

Fixed with an atomic check-and-claim under `global_sm_lock`, 409 on the
second caller, released in a `finally`. Verified live: three rejections
logged, one machine on the floor.

**The cause is not fixed.** TECH_DEBT item 1a: the endpoint needs to return
202 immediately and run in a background thread. The polling half already
exists, since the UI polls `/api/inference/state` and that response already
carries `autonomy_state`. This was the user's own call for the next session.

### 2. The retry was throwing away successful grasps

The grasp verification reported `Depth delta: -1.0mm` against a 50mm
threshold, called it a failure, and retried. The retry's only action is
re-writing `S0:<GRASP_CLAW_ANGLE>`, the command the claw is already holding,
so it cannot improve a grip. The servo trace for that run shows exactly two
writes, both `S0:180`, and no open command between them. Nothing in software
ordered a release, but the bottle came out during the retry.

Depth verification now logs what it saw and keeps the grip. Retries that
mean something (execution failure, exception) are untouched. Reversible via
`GRASP_RETRY_ON_DEPTH_CHECK` in `bot/autonomy.py`.

### 3. The depth check is unit-broken, not useless — and is probably salvageable

This corrects what was said earlier in the session and what TECH_DEBT item 2
implies. `verify_grasp_success()` has three bands: above +50 success, below
-10 failure, and in between it returns merely whether the delta is positive.
Every run lands in that middle band, so the verdict has been the sign of a
one-millimetre measurement.

The reason it lands there is that the threshold is in real millimetres while
the deltas are **raw sensor units**, and raw times eight is real. Convert
first and the three runs read +64mm, +72mm and -8mm: the two good grasps
clear the 50mm bar cleanly and the failed one does not. **The check would
have been right all three times.**

Three data points is not proof, and the +8 could be the claw entering frame
rather than the bottle rising, but item 2 now looks like a unit conversion
rather than a redesign or a removal.

---

## The open hardware question, which is now the main one

Late in the session the claw was closed on the bottle at angle 70 by direct
command at 12:11:03, with instructions to leave it closed. It gripped
correctly and then **relaxed on its own**.

What that rules out, from the log and the firmware:

- **Software did not release it.** After the `S0:70` write there is one more
  line, the HTTP 200, and then nothing. No further servo or motor command.
- **The firmware cannot relax on its own.** `gripperServo.attach()` runs once
  in `setup()`, there is no `detach()` anywhere, and `STOP`/`SERVO_STOP` are
  explicitly a no-op for the servo.
- **It was not an Arduino reset.** A reset re-runs `setup()`, which writes
  `SERVO_NEUTRAL` (90). From 70 that is *more* closed. The jaws loosened.

So the Arduino kept sending valid pulses and the servo stopped obeying them,
which means power or thermal.

**The power layout makes this plausible.** Per HARDWARE.md there is a single
LM2596 buck converter producing one 5V rail shared by the Jetson, the cameras
and the servo. The Astra Pro alone draws 1 to 2A.

**This reframes the whole grip history.** The bottle has been surviving the
grasp and dying during retreat, which was attributed to torque fade from
heat. Retreat is also when all four motors pull hardest from the same
battery feeding that converter. Supply droop explains the timing better, and
explains why grippier jaws helped. The wrinkle is that it relaxed with the
motors idle, so the margin is thin even at rest.

**The decisive test is a multimeter across the 5V rail while the jaws hold**,
watching for sag below ~4.8V and further sag when the motors spin. If
confirmed, the fix is a separate regulator for the servo with a common
ground. The cheaper discriminator is whether the jaws also relax closing on
nothing, which separates stall current from thermal.

---

## Also open

- **~5cm overshoot on approach.** Consistent across runs. Prime suspect is
  the standoff: every approach logs `incl. 10mm standoff`, meaning the robot
  drives the full camera-to-object distance minus one centimetre, but the
  depth sensor measures from the camera and the claw is not at the camera.
  **Unresolved because it needs a ruler**: measure lens to closed-jaw
  position. ~50-60mm confirms it and the fix is one constant. The other
  candidate is the 110mm coast margin. Logged distances (1462, 1518, 1630mm)
  cannot separate a constant offset from a 3.3% scale error; two runs at
  1.25m and 1.9m would.
- **The stillness gate has never once passed.** Four for four timeouts at 15s,
  reporting motion of 8 to 24 against a threshold of 5.0 that was calibrated
  at 2.4 to 2.9 on July 18. Suspicion: that calibration used an empty claw,
  and a held bottle sitting in the differenced region keeps the number high,
  meaning a successful grasp is what guarantees the gate fails. Every good
  run pays 15 seconds of the servo stalling. TECH_DEBT item 6.
- **ALIGN corrects nothing** but prints `✓ Alignment check passed`. TECH_DEBT
  item 19.
- **The approach angle is degenerate**: `atan2` from image centre to the grasp
  point, so anything on the floor reads ~270°, and that value is fed to the
  servo that also works the claw. Recorded 269.97, 276.6, 276.8, 279.4.
  TECH_DEBT item 20.
- **Both UI depth readouts show raw sensor units labelled "mm"**, missing the
  8.0x that autonomy applies, so the screen shows about one eighth of the
  real distance and the tape gauge's 0-800 "mm" is really 0-6.4m. Not filed
  yet. Note this is inconsistent with the user's recollection of the UI
  reading 1.75m, which was never resolved.
- **Molmo2-ER warm-up is skipped on every boot** because `TEST_IMAGE_DIR` in
  `control_ui.py:73` is an absolute Mac path, so the first inference of each
  session pays a Modal cold start. Worth fixing before filming.
- **`camera_available` is set False at `control_ui.py:289` and never assigned
  again**, so `/api/status` reports the camera unavailable while it streams.

---

## Gotchas worth not rediscovering

- **`pkill -f control_ui.py` over SSH kills the SSH shell**, because the
  remote command line contains that text. Bracket it as `control_[u]i.py`,
  and keep the bracketed pattern out of any command that also mentions the
  plain filename (a `nohup python3 -u control_ui.py` later in the same line
  re-arms the self-match). Splitting into two SSH calls is the reliable fix.
- **Flask serves on 5002, not 5000.**
- **The claw endpoint's comments are inverted.** `control_ui.py:781` maps
  `open` to 0° commented "closes the gripper" and `close` to 180° commented
  "opens the gripper physically". Verified live: **180 closes, 0 opens.**
  The servo endpoint docstring and `grasp()` are correct; that comment is not.
- Restarting `control_ui.py` runs a safety startup that neutralizes the claw
  to 90, which will squeeze anything still in the jaws.
- `timeout` is not available on this Mac's shell; use a Python sleep instead.

---

## Where to pick up

The user was about to run with `GRASP_CLAW_ANGLE = 65` and had been offered,
but had not accepted, a standoff bump from 10mm to 60mm to stop the 5cm
overshoot knocking the bottle over. **That run has not happened yet.** In the
log, look for `Claw gripping at angle 65`, a single grasp attempt, and
whether the bottle is still held when retreat finishes.

Priority order after that:

1. **The multimeter test on the 5V rail.** It is the only thing standing
   between this project and a reliable grip, and no amount of code will
   resolve it.
2. **The ruler measurement** for the standoff, which decides the overshoot fix.
3. TECH_DEBT item 1a, making the retrieve endpoint non-blocking, which the
   user explicitly flagged as the near-future item.

Preserved logs on the Jetson, oldest first: `/tmp/cui_run_3way.log` (the
three-machine pileup), `/tmp/cui_run_grasp_retry.log` (retry drops the
bottle), `/tmp/cui_run_claw180.log` (two clean runs at claw 180, both
overshooting ~5cm), `/tmp/cui_run.log` (current).
