# AccessBot Session Handoff — June 14 2026 (the Lab, PM)

## TL;DR

Spent the session debugging why RETRIEVE crashed, and fixed the depth-sensing chain end to end. **The autonomy depth read now works correctly** — it reads real, stable depth (~245mm) at the object's grasp point every step. The **only remaining blocker is a decision, not a bug**: the object sits at ~245mm, inside the Astra Pro's 300mm minimum-range gate (`DEPTH_MIN_MM`), so `_validate_depth()` rejects it. Either reposition the bottle to ~40cm+ or lower the threshold.

Also: the **Arduino Mega is still silent** (no `READY`, zero bytes) — separate hardware item for the bench. And a new **grasp-verification design doc** (microswitch tactile sensing) was committed.

**Jetson at the Lab:** `<jetson-ip>` (<jetson-user>/<jetson-password>). Run Flask **unbuffered** (`PYTHONUNBUFFERED=1 python3 -u`) so autonomy `_log()` output isn't trapped in the stdout block buffer.

---

## What Got Fixed Today (in order)

| Commit | Fix |
|--------|-----|
| `47e6371` | Skip APPROACH movement-check when depth invalid (was aborting on step 1 because constant 1000mm fallback → distance_change=0) |
| `73ff2de` | **Read depth at grasp point, not frame center** (center pixel read 0 → false "no signal"). Added `depth_at_point_callback` wired to `depth_at_point_sync()` |
| `2e70e0d` | Make MolmoPoint `[DIAGNOSTIC-4a]` print None-safe (crashed the graceful no-object path with TypeError on `:.1f` of None) |
| `fc5047d` | Add `[read_sensors]` diagnostic prints (temporary) |
| `2b4720d` | Remove those diagnostic prints after they did their job |
| `f0c8424` | New doc: `GRASP_VERIFICATION.md` (microswitch tactile feedback plan) |
| `56a626b` → `7bdd622` | Grasp-verification doc: mechanical bounce fix → final deterministic fixed-count debounce |

Earlier in the day (prior session): `88c14bd` wired autonomy to the active MolmoPoint+Molmo2-ER pipeline; `288f84b` fixed reversed motor directions; `de9c889` fixed VQA punctuation normalization; `5ba7d41` added MotorController serial diagnostics.

---

## The Depth Chain — Now Proven Working

Diagnostic output from the last RETRIEVE confirmed every link:

```
[read_sensors] branch check: callback=True, scan=True, grasp_x=586.1, grasp_y=293.5
[read_sensors] Calling callback with: grasp_x=586.1, grasp_y=293.5, rgb_w=1280, rgb_h=720
[read_sensors] Callback returned: depth_mm=252      ← REAL depth at the object
[read_sensors] Before validation: depth_mm=252
[read_sensors] After validation: is_valid=False     ← rejected: 252 < DEPTH_MIN_MM (300)
```

Readings were stable across all 30 steps: 252, 244, 253, 241, 255, 241, 253, 243, 246, 246 mm. (Stable rather than decreasing = motors aren't actually moving, consistent with the dead Arduino.)

**Root cause of the old "No depth signal":** `read_sensors()` sampled the depth-map **center pixel** `[60,80]`, which lands on a no-return region when the object is off-center → 0 → invalid. The inference pipeline read the **grasp point** and got ~245mm. Fix reuses that same `get_depth_at_point()` neighborhood-median path via a callback.

---

## THE Remaining Blocker (decision needed)

`bot/autonomy.py`: `DEPTH_MIN_MM = 300`. Object is at ~245mm → `_validate_depth()` returns False → APPROACH never sees valid depth → 30 steps → `APPROACH_MAX_STEPS` cap → ERROR.

**Two ways forward:**
1. **Physical (cleanest, recommended):** Move the bottle to **~40cm+** so it reads >300mm and clears the gate naturally. Respects the Astra Pro's rated minimum range.
2. **Software:** Lower `DEPTH_MIN_MM` (e.g. 300 → 200). Lets this close object through but accepts sub-spec readings (Astra is rated ≥300mm; the ~245mm readings looked stable but are technically out of spec).

Once past the gate, APPROACH should finally hand off to ALIGN → GRASP.

---

## Known Open Items

1. **Arduino Mega silent** — `/dev/ttyACM0` opens fine, but the Mega sends zero bytes (no `READY`). Not a Linux/serial problem; it's firmware/power/wiring/auto-reset on the Mega. `MotorController.__init__` only *warns* on no-READY (doesn't raise), so `robot` is a valid object — motors just won't physically move. **Bench item.**
2. **Temporary NO-GO bypass still in place** — `_step_scan()` proceeds to APPROACH even when VQA says NO_GO (marked `TODO: PRODUCTION`). Remove before production; gate APPROACH on `decision == "GO"`.
3. **`confidence: very` truncation** — `extract_vqa_response()` keeps only the first token, so "very low"/"very high" collapse to "very", and the confidence gate `in ["low","very low"]` never matches. Cosmetic-ish but real; fix when convenient.
4. **APPROACH with permanently-invalid depth** still ends at the 30-step cap (ERROR). That's the intended safety behavior, not a bug.

---

## How to Run a Test (copy-paste)

```bash
# Deploy latest
sshpass -p <jetson-password> ssh jetson@<jetson-ip> 'cd ~/porch-patrol && git pull origin main'
sshpass -p <jetson-password> ssh jetson@<jetson-ip> "pkill -f '[c]ontrol_ui[.]py'"
# Restart UNBUFFERED (critical — else autonomy _log() output is buffered away)
sshpass -p <jetson-password> ssh jetson@<jetson-ip> 'cd ~/porch-patrol && source venv/bin/activate && PYTHONUNBUFFERED=1 nohup python3 -u control_ui.py > /tmp/flask.log 2>&1 < /dev/null &'

# Wait for "Running on", then SEARCH (object_type read from inference_state) then RETRIEVE.
# No curl on the Jetson — use python3 urllib:
sshpass -p <jetson-password> ssh jetson@<jetson-ip> 'python3 -c "
import urllib.request, json, time
d=json.dumps({\"object_type\":\"prescription bottle\"}).encode()
r=urllib.request.Request(\"http://localhost:5002/api/inference/search\",data=d,headers={\"Content-Type\":\"application/json\"},method=\"POST\")
print(urllib.request.urlopen(r,timeout=30).read().decode())
for i in range(60):
    s=json.loads(urllib.request.urlopen(\"http://localhost:5002/api/inference/state\",timeout=10).read().decode())
    if not s.get(\"active\"): print(\"decision:\",s[\"steps\"][\"molmo2er\"][\"decision\"],\"depth:\",s.get(\"depth_at_grasp_mm\")); break
    time.sleep(2)
"'
# Then POST /api/inference/retrieve the same way; inspect:
sshpass -p <jetson-password> ssh jetson@<jetson-ip> 'grep -E "\[autonomy|\[AUTONOMY" /tmp/flask.log | tail -50'
```

---

## Environment Notes / Gotchas

- **Two Jetsons:** Lab = `<jetson-ip>`, home = `<jetson-ip>`. Only one is reachable depending on location.
- **Unbuffered Flask is mandatory for debugging.** `autonomy._log()` uses plain `print()` (no flush); block-buffered to the redirected log file, so its output vanishes until the buffer fills. `[grasp]`, `[AUTONOMY-INFERENCE]`, `[MotorController]`, `[read_sensors]` all use `flush=True` and show immediately.
- **No `curl` on the Jetson** — use `python3 -c "import urllib.request..."`.
- **pkill self-match over SSH:** use `pkill -f '[c]ontrol_ui[.]py'` (bracket trick) so the SSH command doesn't kill itself.
- `object_type` for RETRIEVE comes from `inference_state` (populated by SEARCH), not the request body. Run SEARCH first.

---

## Architecture Quick Reference

- **Inference (sync, for autonomy):** `control_ui.run_inference_sync()` → `GraspExecutor.execute()` → dict with grasp_point, decision, img_width/height
- **Depth at point (for autonomy):** `control_ui.depth_at_point_sync()` → `poll_camera_frames()` (refresh `latest_depth_frame`) → `get_depth_at_point(x,y,w,h)` (5×5/7×7 neighborhood median, RGB→depth mapping)
- **State machine:** `bot/autonomy.py` `AutonomyStateMachine` — IDLE→SCAN→APPROACH→ALIGN→GRASP→RETREAT→DROP→IDLE. `ScanResult` wraps the executor dict.
- **Callbacks wired in** `start_autonomy()`: `inference_callback=run_inference_sync`, `depth_at_point_callback=depth_at_point_sync`.

---

## Next Session — Start Here

1. Reposition bottle to ~40cm (or decide to lower `DEPTH_MIN_MM`).
2. Deploy + restart unbuffered, run SEARCH → RETRIEVE.
3. Watch for APPROACH reaching valid depth → transition to **ALIGN** (new territory — hasn't run yet).
4. If ALIGN/GRASP misbehave, the traceback logging is already in place on every except block.
5. Hardware track: get the Arduino Mega talking (`READY` on serial) so motors actually move.
6. Build track: `GRASP_VERIFICATION.md` — microswitch parts arrive Tue Jun 16.

---

**Generated:** June 14 2026 (PM), the Lab
**HEAD at handoff:** `7bdd622`
