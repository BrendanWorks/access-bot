# Tech debt and cleanup recommendations

Written July 18 2026 after a full-repo audit (import tracing, Modal
deployment verification, dead-code quarantine). Companion to MAP.md, which
documents what is live. This file is the to-do list; MAP.md is the map.

Everything below was observed, not guessed. Where a claim needed hardware or
a deployed service to verify, the verification step is spelled out.

Tag `golden-runs-2026-07-18` marks the last commit verified live on the
robot. If anything here goes wrong, that is the rollback anchor.

---

## P0 — Next Jetson session (gates everything else)

### 1. Sync the Jetson and prove nothing broke
The July 18 cleanup (junk removal, docs reorg, `legacy/` quarantine) was
done entirely from the Mac. The Jetson has not pulled it.

```bash
git pull
systemctl status porch-patrol   # MUST be inactive/not-found (unit launches quarantined bot.main)
crontab -l | grep -E 'bot.main|robot_control|app.py'   # must be empty
python3 -u control_ui.py        # full smoke test: SEARCH -> autonomy run
```

Only after this passes is deleting `legacy/` (the final cleanup phase) on
the table. See `legacy/README.md` for the full preconditions.

### 2. Grasp-success depth check is unreliable in both directions
It reported failure on good grasps (triggering retries that used to drop
the object) and success on misses. The retry-opens-claw bug is fixed, but
the check itself is still bad data driving behavior.
**Recommendation:** remove it or rework it; until then treat its output as
noise. A camera-based check (object present in claw region of the frame)
would at least fail in only one direction.

### 3. `log_grasp_result_to_csv()` throws every run
Unexpected `confidence` kwarg; caught and logged, harmless but noisy.
Two-line fix, but it is live robot code — fix and verify on the Jetson,
not blind from the Mac.

---

## P1 — Code debt in the live system

### 4. Two Molmo2-ER Modal apps are deployed and BOTH are load-bearing
- `control_ui.py:341` hardcodes the **v1** URL (`molmo2-er-grasp-reasoning`)
- `bot/grasp_executor.py:27` hardcodes the **v2** URL (`...-v2`)

That is two A100-class Modal apps doing one job.
**Recommendation:** point control_ui at v2, verify a full autonomy run on
the robot, then `modal app stop molmo2-er-grasp-reasoning`. Do not stop v1
before the robot verification — the manual SEARCH path goes through it.

### 5. Hardcoded Modal URLs
The two URLs above are baked into source while every other endpoint comes
from `.env` (`DROPPED_OBJECT_ENDPOINT`, `MOLMO_CLASSIFIER_ENDPOINT`).
**Recommendation:** move both to `.env` when doing item 4 — same testing
cost, and rotating endpoints stops requiring code edits.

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

---

## P2 — Needs verification before acting

### 10. `ui/` directory is probably dead
Old dropped-objects HTML UI plus a uvicorn server (`ui/server.py`), served
by the gen-1 Makefile's `make ui` target (now in `legacy/Makefile`). The
live UI is Flask `templates/` + `static/`.
**Verify:** nothing imports or serves `ui/` (import trace already found
nothing live), then move to `legacy/`.

### 11. `porch-patrol-inference` carries dead endpoints alongside a live one
The robot's dropped-object endpoint lives in the same Modal app
(`modal_app/inference.py`) as the gen-1 doorbell/theft classifier
endpoints. Slimming it means redeploying a live robot dependency.
**Recommendation:** low priority; fold into item 4's robot-verification
session. Never stop this app — see MAP.md for the four live Modal apps.

### 12. ~12 stale-looking Modal apps from other projects
June 19-23 experiments visible in `modal app list`: `olmocr`,
`olmocr-direct`, `olmocr-processor`, `olmocr-verify`, `pdf-marker-processor`,
`molmo-alttext-service`, `molmo-alttext-service-clean`, `molmo-final-alttext`,
`molmo-http-endpoint`, `molmo-simple`, `molmo-vllm-alttext`,
`pdfaccess-alttext`. They belong to the happypdf/WCAG repos, not this one.
Deployed-idle apps cost nothing (scale to zero), so this is hygiene, not
urgency. **Audit from the happypdf repo** (which endpoints does its prod
actually call?) before stopping anything.

### 13. `BACKLOG.md` and `DECISIONS.md` predate the golden runs
Both dated June 10, before depth calibration, encoder retreat, the grasp
fixes, and POV recording existed. Some entries are likely resolved or
obsolete. **Recommendation:** skim and prune; move dead entries to
`docs/archive/`.

---

## P3 — Small stuff

### 14. README overstates the hardware
The architecture paragraph says alignment is "servo-driven pan/tilt to the
detected angle." There is no pan servo — pan and claw are ONE servo, and
panning is done with the wheels (the misconception behind the July 18
grasp-retry bug). Portfolio-facing accuracy fix.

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

## Hardware (not code debt, but the top open issue)

**Grip reliability.** Take 15 lost the bottle mid-retreat on a clean
single-attempt grasp — suspected servo holding-torque fade (the servo sits
stalled against the object 15s+ per run) and/or smooth-jaw-on-smooth-bottle
friction. Software levers are exhausted; the claw also bottoms out
mechanically near 60°, so grip-angle tuning above that does nothing.
**Next step is physical:** grippy material on the jaws, a lighter bottle,
or a stronger servo. Two-minute experiment, no code.
