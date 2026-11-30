# Tech debt and cleanup recommendations

Written July 18 2026 after a full-repo audit (import tracing, Modal
deployment verification, dead-code quarantine). Companion to MAP.md, which
documents what is live. This file is the to-do list; MAP.md is the map.
Updated November 30 2026 after a README audit against the code (items 4,
5, 11, 14, 20, the going-public checklist and the grip section changed;
items 21-23 are new).

Everything below was observed, not guessed. Where a claim needed hardware or
a deployed service to verify, the verification step is spelled out.

Tag `golden-runs-2026-07-18` marks the last commit verified live on the
robot. If anything here goes wrong, that is the rollback anchor.

---

## P0 — Next Jetson session (gates everything else)

### 1. ~~Sync the Jetson and prove nothing broke~~ DONE July 25
Jetson pulled to `cbd44dd` and beyond. Verified: systemd unit inactive,
no gen-1 crontab entries, nothing live imports `legacy/`, all live files
compile, `control_ui.py` boots on the reorganized tree (depth 28fps/0
errors, RGB on /dev/video0, serial open), and a full SEARCH -> autonomy
run executed on the floor.

Deleting `legacy/` (the final cleanup phase) is now on the table. See
`legacy/README.md` for the remaining preconditions.

### 1a. Flask gives no feedback while a retrieval is running
`/api/autonomy/start` runs the whole sequence inside the request handler,
so the POST does not return for the length of the run and the UI looks
dead. That is what produced the three-machine pileup on July 25: three
clicks in 28 seconds because nothing on screen acknowledged the first.

Item 18 below is now a guard against the consequence, not a fix for the
cause. The fix: return 202 immediately and let the run continue in a
background thread. The polling half already exists -- the UI polls
`/api/status` and `/api/inference/state`, and the latter already carries
`autonomy_state` -- so the work is returning early, keeping `control_state`
updated from the worker, and having the button show in-progress and
disable itself until the state returns to IDLE or ERROR.

Changes the request contract, so it wants its own session rather than
being wedged in between robot runs.

### 2. Grasp-success depth check is unreliable in both directions
It reported failure on good grasps (triggering retries that used to drop
the object) and success on misses. The retry-opens-claw bug is fixed, but
the check itself is still bad data driving behavior.
**Recommendation:** remove it or rework it; until then treat its output as
noise. A camera-based check (object present in claw region of the frame)
would at least fail in only one direction.

July 25 added a third failure mode: it can decline to answer at all
(`⚠️ Cannot verify grasp, invalid depth: 137mm`, below `DEPTH_MIN_MM`),
and the recorded `depth_delta_mm` was 2mm and 1mm on the two attempts.
At grasp range the object fills the frame, so the reading falls under the
150mm floor exactly when the check is needed most.

### 3. ~~`log_grasp_result_to_csv()` throws every run~~ DONE July 25
Worse than the noisy-kwarg it looked like: autonomy passed eight kwargs
the function never declared, so it raised before writing anything and no
grasp had ever been logged. Signature now matches the caller, the
scan-derived fields have columns to land in, and the path is repo-relative
(`Path.home() / "porch-patrol"` would have broken on the rename in item
16). Verified live on the Jetson: two rows written on the July 25 run.

---

## P1 — Code debt in the live system

### 4. Two Molmo2-ER Modal apps are deployed, but only v2 does real work
- `control_ui.py:341` hardcodes the **v1** URL (`molmo2-er-grasp-reasoning`),
  and the only thing that uses it is the startup warm-up
  (`warm_up_molmo2er()`).
- `bot/grasp_executor.py:27` hardcodes the **v2** URL (`...-v2`). Every
  real Molmo2-ER call goes here, from both autonomy and the UI's manual
  SEARCH (`_run_inference_pipeline()` builds a `GraspExecutor`).

Corrected November 30 2026: an earlier version of this item said the
manual SEARCH path goes through v1. It does not. The practical effect is
that the warm-up loads Molmo2-ER on v1's container while the first real
call still cold-starts v2. v1's source is also not in this repo.
**Recommendation:** point the warm-up at v2's `/api/grasp-reason`, verify
on the robot that the first SEARCH after boot is faster, then
`modal app stop molmo2-er-grasp-reasoning`.

### 5. Hardcoded Modal URLs
Four places, not two: `control_ui.py:25` (the `DROPPED_OBJECT_ENDPOINT`
default, which is the MolmoPoint URL), `control_ui.py:341` (v1 warm-up),
and `bot/grasp_executor.py:26-27` (`MOLMOPOINT_ENDPOINT`,
`MOLMO2ER_V2_ENDPOINT`). `backend/molmo_7b_d_final.py:7` also names the
account slug in a docstring. `GraspExecutor` ignores `.env` entirely, so
setting `DROPPED_OBJECT_ENDPOINT` does not change where detection goes.
**Recommendation:** move all of them to `.env` when doing item 4. Same
testing cost, and rotating endpoints stops requiring code edits.

### 6. DROP stillness gate has a long timeout tail
The camera-based stillness check times out at 15s when people or pets move
in frame, which pads the end of every filmed run.
**Recommendation:** consider a fixed ~6s settle — simpler, deterministic,
and the encoder/camera can't be trusted to do better (see MAP.md hardware
truths).

### 7. depth_wrapper stalls periodically, root cause unknown
The watchdog restarts it and `read_sensors` now tolerates the ~24s gap, so
it self-heals, but the underlying cause was never found.
**Diagnostic already in place:** `bot/depth_test.py` (run on the Jetson)
prints raw sensor data with no fallbacks.

### 8. Zero test coverage on live code
`tests/` contains 5 tests — all for the gen-1 doorbell classifier's
response parser. Nothing covers the autonomy state machine, depth scaling,
retreat math, or grasp sequencing.
**Recommendation:** extract the pure logic (8.0x depth scaling, encoder
tick -> mm conversion, state-transition decisions) into functions testable
without hardware, and grow `make test` around them. Do this BEFORE any
refactor of control_ui.py.

### 9. `control_ui.py` is a 1,737-line monolith
It works and was verified end-to-end on July 18. Do NOT refactor it until
item 8 provides a safety net and the robot is available for verification.
Listed here so nobody "cleans it up" casually.

### 18. ~~Nothing stopped two autonomy runs at once~~ DONE July 25
Each POST to `/api/autonomy/start` built its own `AutonomyStateMachine`
and they drove the same wheels. Also a safety hole: every start overwrote
`global_sm`, which emergency stop and the voice handler hold, so E-STOP
reached only the newest machine while the others kept moving.
Atomic check-and-claim under `global_sm_lock`, 409 on the second caller,
released in a `finally`. `/api/inference/retrieve` delegates here and is
covered. The cause is item 1a; this only bounds the damage.

### 19. ALIGN is a no-op that prints a checkmark
`bot/autonomy.py` ALIGN logs the target angle, prints
`✓ Alignment check passed (demo: no IMU available)`, and transitions to
GRASP without correcting anything. Placement accuracy is entirely on
whoever set the object down. The checkmark reads like a verification and
is not one, which is misleading in a log that will be portfolio-facing.
**Decide:** make it real (wheel-based pan, since there is no pan servo)
or say plainly in the log that alignment is not corrected.

### 20. The approach angle is degenerate for anything on the floor
`bot/grasp_executor.py:229` computes `atan2` from image center to the
grasp point, so it reports where the object sits in the frame rather than
how the object is oriented. Anything on the floor ahead of the robot is
below center, which is ~270°, and the July 25 run recorded 269.97° on
every attempt.
Updated November 30 2026: the angle no longer reaches the servo.
`RobotController.grasp()` (`bot/robot_controller.py:842+`) only logs
`approach_angle`, and the pan angle it computes from the grasp x is not
written (pan and claw are the same servo). So the value is display-only:
logs, UI and the CSV. Molmo2-ER does not currently supply an orientation
either; the `APPROACH_ANGLE` prompt exists in `modal_app/prompts.py` but
is not in `get_vqa_questions()` (the question list skips index 4).
**Decide alongside item 19:** either derive a real orientation or stop
labelling the image-plane direction as an "approach angle" in the UI.

### 21. Dead inference pipeline still loaded at boot
`bot/inference_client.py`'s `DroppedObjectClient` is constructed by
`control_ui.py:948`, `run_autonomy.py:229` and
`scripts/run_autonomy_with_video.py:46`, but `classify_and_grasp()` is
never called. Autonomy uses `inference_callback` (GraspExecutor) instead.
That method is the only route to the AprilTag stage, the Molmo-7B-D
classifier (`molmo-7b-d-api`) and the Claude fallback, so none of them run.
Side effects that remain: the module's top-level `import anthropic` makes
`anthropic` a boot dependency, the constructor builds an AprilTag detector
if `pupil_apriltags` is installed, and `autonomy.py` still has AprilTag
branches in SCAN and an AprilTag TODO in DELIVER.
**Recommendation:** stop constructing `DroppedObjectClient` in the live
entry points (pass `None`), move `inference_client.py` and
`backend/molmo_7b_d_final.py` to `legacy/`, drop the AprilTag branches,
then `modal app stop molmo-7b-d-api`. Robot run required, since it
touches `control_ui.py`.

### 22. "Very Low" confidence slips past the gate
`extract_vqa_response()` keeps only the first word, lowercased, so a
Molmo2-ER answer of "Very Low" becomes `very`. The gate at
`bot/grasp_executor.py:515` checks for `"low"` or `"very low"`, so
`very` never matches and a very-low-confidence scan falls through to GO.
"Very High" also becomes `very`. Low impact while the gate is bypassed
(autonomy.py SCAN), but fix it before the gate is turned on.

### 23. Depth range constants disagree, and validation runs before scaling
HARDWARE.md says the Astra Pro range is 150-373mm, `autonomy.py`
comments say 250-5000mm and 300-10000mm, `DEPTH_MIN_MM` is 150,
`APPROACH_TARGET_MM` is 300 (and unused), and the README states a ~300mm
minimum. Separately, SCAN validates the raw depth sample against
`DEPTH_MIN_MM`/`DEPTH_MAX_MM` and only then multiplies by 8.0
(`autonomy.py:654`, and the same pattern at 712 and 774), so the effective scaled window is 1200-80000mm.
**Recommendation:** confirm the minimum range against Orbbec's datasheet
for this exact unit, decide whether the 8.0 factor is a unit conversion
or a calibration, validate after scaling, and make the docs agree.

---

## P2 — Needs verification before acting

### 10. ~~`ui/` directory is probably dead~~ DONE July 18
Verified nothing live references it; moved to `legacy/ui/`. The live UI is
Flask `templates/` + `static/`.

### 11. `porch-patrol-inference` may still serve dead endpoints
Updated November 30 2026: the current `modal_app/inference.py` defines
only `dropped_object_endpoint` (MolmoPoint). The gen-1 porch endpoint is
gone from source, and `classifier.py` is not imported by it. If the
deployed app still answers on a porch URL, it was deployed from older
source. `scripts/test_inference.py` and `.env.example`'s
`PORCH_ENDPOINT_URL` still target that porch endpoint, so the script no
longer tests anything the robot uses.
**Recommendation:** next time this app is redeployed anyway, check the
deployed endpoint list, and retire or rewrite `scripts/test_inference.py`
to call `dropped_object_endpoint` with an `object_type`. Never stop this
app. It is MolmoPoint.

### 12. ~12 stale-looking Modal apps from other projects
June 19-23 experiments visible in `modal app list`: `olmocr`,
`olmocr-direct`, `olmocr-processor`, `olmocr-verify`, `pdf-marker-processor`,
`molmo-alttext-service`, `molmo-alttext-service-clean`, `molmo-final-alttext`,
`molmo-http-endpoint`, `molmo-simple`, `molmo-vllm-alttext`,
`pdfaccess-alttext`. They belong to the happypdf/WCAG repos, not this one.
Deployed-idle apps cost nothing (scale to zero), so this is hygiene, not
urgency. **Audit from the happypdf repo** (which endpoints does its prod
actually call?) before stopping anything.

### 13. `BACKLOG.md` archived; `DECISIONS.md` needs a refresh
BACKLOG.md (June 10) moved to `docs/archive/` on July 18 — it was mostly
pre-June-4-demo prep and calibration work that later sessions completed.
Possibly salvageable from it: the "Web UI/UX Polish & Accessibility"
section and the "Production Roadmap" tail.
DECISIONS.md stays at root — an engineering-decisions log is strong
portfolio material — but it predates the July milestones. Refresh it with
the camera-gated DROP, encoder-distance RETREAT, and one-servo discoveries
before the repo goes public.

---

## P3 — Small stuff

### 14. ~~README overstates the hardware~~ DONE November 30
README rewritten against the code (commit `4df4abb`). It now separates
what works, what is experimental and what is not built, and marks unknowns
as TODO (build cost, Jetson install steps, OrbbecSDK version, motor driver
model, latency, success rate).

### 15. No systemd unit for the live app
The old unit (quarantined in `legacy/systemd/`) launched gen-1 `bot.main`.
If boot-start of `control_ui.py` is ever wanted, write a fresh unit; do not
resurrect the old one.

### 16. Mac-side only (not in the repo)
- Two virtualenvs, `.venv` (449MB) + `venv-mac` (189MB): pick one, delete
  the other (`pip install -r requirements.txt` recreates it).
- The Mac checkout folder is still named `porch-patrol` though the GitHub
  repo is `access-bot`. Rename is optional and will break absolute paths.
- Untracked local artifacts (v2_*.json, tools/*.png, personal PDFs in
  docs/) are hidden via `.git/info/exclude` on the Mac, not `.gitignore`.

---

## Going public — the flip-time checklist

The plan is to make this repo public as a portfolio piece once grip
reliability is solved and there's golden-run video to lead the README.
The July 18 scrub masked the Modal account slug and most Jetson
credentials in docs and legacy code, but **git history still contains
every secret and the repo's endpoints have no auth**.

Found November 30 2026: the scrub missed some files. The working tree
still has the default Jetson login (`jetson/jetson`) in
`docs/archive/HANDOFF_06142026_PM.md:9` and as `sshpass -p "jetson"` in
`docs/archive/HANDOFF_2026-06-10.md:45-62`. Private IPs (10.0.0.193,
192.168.0.174) appear throughout `docs/archive/`, and three archived docs
name a person's home as a test location (`HANDOFF_07042026.md`,
`HANDOFF_06142026_PM.md`, `DEMO_QUICK_REFERENCE.md`). A scan of the full
history (455 commits) found no API keys or tokens and no committed `.env`.
The password appears about 29 times in history. Also note that the Flask
UI listens on 0.0.0.0:5002 with no auth, so anyone on the robot's network
can drive it. Do ALL of the following in one
session, with Jetson access, immediately before flipping visibility:

1. **Move the hardcoded endpoint URLs to `.env`** in `control_ui.py:25`
   and `:341`, `bot/grasp_executor.py:26-27`, and
   `backend/molmo_7b_d_final.py` (items 4-5 above), then verify a full
   autonomy run on the robot. These three files are the only remaining
   places the real account slug appears in the working tree — kept there deliberately because editing live robot
   code blind was riskier than the exposure in a private repo.
2. **Add auth to the Modal endpoints** (Modal proxy auth or a shared
   token checked in the endpoint) — the four live apps are listed in
   MAP.md. Alternatively rename the apps so every historical URL dies.
   Without this, anyone reading the git history can invoke your A100s.
3. **Rewrite history**: `git filter-repo --replace-text` mapping the
   account slug and the old Jetson password to placeholders, plus
   `--strip-blobs-bigger-than 1M` to drop the deleted JPGs/weights
   (~30MB of dead blobs; also shrinks clone size). Force-push, then
   **re-clone on the Jetson** (its clone becomes incompatible). The tag
   `golden-runs-2026-07-18` must be re-pointed or re-created after the
   rewrite.
4. **Change the Jetson SSH password** — the old one is in pre-rewrite
   history forever once cloned by anyone, and it was weak anyway.
5. **Refresh `AUTONOMY_README.md`** (item 17 below) and `DECISIONS.md`
   (item 13), and scrub or remove the `docs/archive/` files listed above
   (credentials, private IPs, the home location) before the history
   rewrite, so they don't survive into the new history.
6. **Embed the golden-run video** at the top of the README, re-check the
   repo description, then flip visibility.

### 17. `AUTONOMY_README.md` is the flagship doc and it's stale
Dated June 2: predates PAN_CENTER, stored-depth-at-SCAN, encoder-distance
RETREAT, camera-gated DROP, and the one-servo reality. It will be the
most-read technical page after the README once public. Needs a careful
accuracy pass against `bot/autonomy.py` as it runs today.

---

## Hardware (not code debt, but the top open issue)

**Grip reliability.** Updated November 30 2026 to match the July 25
findings (`docs/archive/HANDOFF_07252026_GRIP_CALIBRATION.md` and the
comment above `GRASP_CLAW_ANGLE` in `bot/robot_controller.py`). The
earlier diagnosis (holding-torque fade, smooth jaws, needs a stronger
servo) is superseded. The servo was seen going limp with no command sent
and an empty claw, and higher close angles made it worse: more stall
current on the LM2596 5V rail it shares with the Jetson and Astra Pro,
a brownout, and the grip lets go. At 65 and 80 the bottle dropped about
10cm into RETREAT; at 30 it held through about 12m of driving and 8
in-place turns. `GRASP_CLAW_ANGLE` is now 30.
**Next step is physical:** a separate regulator for the servo with a
common ground, then re-test whether a higher angle is useful. If grip
fails before then, lower the angle, don't raise it.
