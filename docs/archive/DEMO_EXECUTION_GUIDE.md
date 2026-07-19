# AccessBot June 4 Demo Execution Guide

**Date:** June 4, 2026  
**Target:** 8/10 successful object pickups  
**Location:** Will's place  
**Duration:** ~30 minutes (10 trials × ~2 min setup + 18s execution)

---

## Pre-Demo Checklist (Do This Morning)

### Hardware Assembly
- [ ] Robot chassis powered on (check battery LED)
- [ ] Motor controller (Arduino Mega) connected to `/dev/ttyACM0`
- [ ] Gripper servo tested (open/close working)
- [ ] Depth camera (Orbec Astra Pro) connected via USB
- [ ] Jetson Orin Nano powered on and SSH-able
- [ ] All cables secure and not pinched

### Software Status
- [ ] Jetson system time is correct (`timedatectl` on Jetson)
- [ ] Flask app starts without errors: `python3 control_ui.py`
- [ ] Web UI accessible: `http://10.0.0.193:5002` (from iPad/laptop)
- [ ] Depth camera visible on web UI (colored heatmap)
- [ ] Motor test passed (wheels spin when commanded)

### Network
- [ ] Jetson connected to WiFi (or ethernet)
- [ ] Jetson has internet for Modal API calls
- [ ] Laptop/iPad on same network for web UI access

### Test Objects
- [ ] Small object ready (prescription bottle, coffee mug, pen holder, etc.)
- [ ] AprilTag 36h11 family printed and attached (10cm × 10cm minimum)
- [ ] Tag clearly visible and high-contrast
- [ ] Object placed at 0.5m, 1.0m, 1.5m distance markers

---

## Day-Of Execution Steps

### Step 1: Start Jetson Services (5 min)

```bash
# SSH into Jetson
ssh jetson@10.0.0.193

# Navigate to repo
cd ~/porch-patrol

# Kill any lingering processes
pkill -f "python3 control_ui.py"
pkill -f "python3 run_autonomy.py"
sleep 1

# Start Flask web app (background)
export LD_LIBRARY_PATH=$HOME/OrbbecSDK/lib/arm64:$LD_LIBRARY_PATH
python3 control_ui.py &
sleep 3

# Verify it started
curl http://localhost:5002/api/state 2>/dev/null | python3 -m json.tool | head -20
```

**Expected output:**
```
✓ Motor controller connected on /dev/ttyACM0
✓ Concurrent RGB+Depth capture initialized
✓ YOLO model loaded
AccessBot Live Control Interface (Unified)
 * Running on http://0.0.0.0:5002
```

### Step 2: Web UI Verification (2 min)

Open browser/iPad to: `http://10.0.0.193:5002`

**Check these:**
- [ ] Color camera feed visible (top panel)
- [ ] Depth heatmap visible (lower right panel)
- [ ] Inference status panel visible (lower left)
- [ ] Motor buttons visible and responsive
- [ ] No error messages in log

If camera not visible:
```bash
# Check depth camera process
ps aux | grep depth_process

# Check USB devices
lsusb | grep -i "astra\|orbbec"
```

### Step 3: Hardware Warm-Up (3 min)

From web UI, test motor control:

1. **Forward button** → Wheels should spin forward
2. **Backward button** → Wheels should spin backward
3. **Left button** → Left wheels should spin (rotate)
4. **Right button** → Right wheels should spin (rotate)
5. **Stop button** → All motion should stop

All motor commands should return instantly and wheels should respond.

### Step 4: Run Demo Readiness Test (5 min)

On Jetson:
```bash
cd ~/porch-patrol
python3 test_demo_readiness.py
```

**Expected output:**
```
✓ PASS: Module Imports
✓ PASS: Motor Controller
✓ PASS: Depth Camera
✓ PASS: Servo Gripper Control
✓ PASS: Inference Endpoints
✓ PASS: Autonomy State Machine

Total: 6/6 passed
✓ All tests passed! Ready for demo.
```

If any test fails, fix it before proceeding. Check troubleshooting section below.

### Step 5: Position Robot for First Trial (1 min)

1. Clear the demo space of obstacles
2. Place AprilTag marker on floor or object
3. Position robot 0.5-1.0m away
4. Ensure good lighting (no shadows on AprilTag)
5. Ensure depth camera has clear view (no reflective surfaces)

### Step 6: Run Single Trial (2 min)

```bash
cd ~/porch-patrol
python3 run_autonomy.py --trials 1 --verbose --log trial_1.json
```

**Watch the output:**
- State machine should transition: IDLE → SCAN → APPROACH → GRASP → RETREAT → DROP → IDLE
- Each state should print progress messages
- Depth readings should make sense (300-1000mm for typical object distance)

**Success criteria:**
- Robot detects AprilTag
- Drives forward in short pulses
- Gripper closes (servo moves)
- Depth increases (gripper has object)
- Robot backs up in short pulses
- Gripper opens (object released)
- Returns to IDLE state

If trial fails, check logs and troubleshoot (see section below).

### Step 7: Run 10 Trials with Tracking (15 min)

Once first trial succeeds:

```bash
cd ~/porch-patrol
python3 run_autonomy.py --trials 10 --log demo_results_$(date +%Y%m%d_%H%M%S).json
```

**During execution:**
- Watch state machine transitions
- Note any failures and what state they fail at
- If failure, pause and debug before continuing

**After 10 trials:**
```bash
# Check results
cat demo_results_*.json | python3 -m json.tool
```

**Success metric:**
- ✓ 8/10 trials successful (>= 80%)
- Each successful trial: IDLE → SCAN → APPROACH → GRASP → RETREAT → DROP → IDLE

If success rate < 8/10:
- Identify failure mode (which state fails most?)
- Adjust parameters in `bot/autonomy.py` (see Parameter Tuning section)
- Re-run trials

### Step 8: Record Demo Video (5 min)

Once you have consistent 8/10+ success:

```bash
# Option 1: Use iPad to record screen while running autonomy
python3 run_autonomy.py --trials 3

# Option 2: Record from Flask web UI with phone camera
# (Shows real-time camera feed + state transitions)

# Save as: accessbot_demo_2026_06_04.mp4
```

---

## Troubleshooting

### Motor Commands Not Working

**Symptoms:** Button clicks don't move wheels

**Check:**
```bash
# Verify Arduino is connected
ls -la /dev/ttyACM0

# Check Arduino connection
lsusb | grep "Arduino\|CH340"
```

**Fix:**
```bash
# Kill Python processes
pkill -f "python3"

# Restart Flask
python3 control_ui.py
```

### Depth Camera Shows All Zeros

**Symptoms:** Depth panel shows "0mm" for all readings

**Check:**
```bash
# Verify depth camera process
ps aux | grep depth_process

# Check Astra is detected
lsusb | grep -i astra
```

**Fix:**
```bash
# Check LD_LIBRARY_PATH
echo $LD_LIBRARY_PATH

# Should include: $HOME/OrbbecSDK/lib/arm64
export LD_LIBRARY_PATH=$HOME/OrbbecSDK/lib/arm64:$LD_LIBRARY_PATH

# Restart Flask
pkill -f "python3 control_ui.py"
python3 control_ui.py
```

### AprilTag Not Detected (SCAN Fails)

**Symptoms:** Robot stays in SCAN state indefinitely

**Check:**
1. Is AprilTag visible on camera? (Check web UI camera panel)
2. Is tag high-contrast? (Black/white, not colored)
3. Is tag family 36h11?
4. Is tag roughly square and perpendicular to camera?

**Fix:**
1. Reprint AprilTag with better contrast
2. Adjust lighting (avoid glare, shadows)
3. Move robot closer or reposition tag
4. Check tag size (should be 10cm+)

### Robot Drives Too Far (APPROACH Overshoots)

**Symptoms:** Robot gets closer than 300mm to object

**Fix:** In `bot/autonomy.py` line 63:
```python
APPROACH_TARGET_MM = 300  # Increase to 350-400 if overshooting
APPROACH_STEP_CM = 5      # Decrease to 3-4 for finer control
```

### Gripper Doesn't Close

**Symptoms:** GRASP state completes but no depth increase

**Check:**
```bash
# Test servo directly
python3 -c "
from bot.robot_controller import RobotController
robot = RobotController()
robot.close_gripper()
"
```

**Fix:**
- Check servo PWM pin connection (GPIO 27 by default)
- Measure voltage at servo (should be ~5V)
- Check servo cable (connector loose?)
- Try servo test in `test_demo_readiness.py`

### Inference Endpoints Timeout

**Symptoms:** SCAN state times out waiting for MolmoPoint response

**Check:**
```bash
# Test Modal endpoint directly
curl -X POST https://brendanworks--porch-patrol-inference-dropped-object-endpoint.modal.run/dropped_object \
  -H "Content-Type: application/json" \
  -d '{"image_b64":"...","object_type":"bottle"}'
```

**Fix:**
- Check internet connectivity: `ping 8.8.8.8`
- Check Modal account/credentials
- Try fallback classifier (Molmo-7B or Claude Vision)
- Increase timeout in `bot/inference_client.py` line ~50

### Robot Won't Back Up (RETREAT Fails)

**Symptoms:** RETREAT state completes but robot didn't move

**Check:**
- Is object still in gripper? Gripper should be closed
- Is something blocking backward motion?
- Is depth sensor reading valid?

**Fix:**
```python
# In bot/autonomy.py:
RETREAT_DISTANCE_CM = 20  # Decrease to 15 if unable to back up
```

---

## Success Criteria (Per Trial)

Each successful trial should show:

| State | Duration | Sign of Success |
|-------|----------|---|
| SCAN | <200ms | AprilTag detected, grasp point returned |
| APPROACH | ~10s | Depth decreases as robot approaches |
| ALIGN | <1s | State transitions to GRASP |
| GRASP | ~2s | Gripper closes, depth increases >50mm |
| RETREAT | ~3s | Robot backs up, depth increases further |
| DROP | <1s | Gripper opens, object released |
| **Total** | **~18s** | Robot returns to IDLE, object on ground |

---

## Parameter Reference

All tunable parameters in `bot/autonomy.py`:

```python
APPROACH_TARGET_MM = 300          # Stop at this distance (mm)
APPROACH_STEP_CM = 5              # Drive this far per step (cm)
APPROACH_MAX_STEPS = 30           # Max 30 steps = ~150cm

ALIGN_ANGLE_TOLERANCE = 10.0      # ±degrees
ALIGN_POSITION_TOLERANCE_CM = 2.0 # ±cm

GRASP_SUCCESS_THRESHOLD_MM = 50   # Depth increase > this = success
GRASP_RETRY_ATTEMPTS = 1          # Retry once if first fails

RETREAT_DISTANCE_CM = 20          # Back up this far

STATE_TIMEOUT_SEC = 60.0          # Abort if stuck >60s
```

### Tuning Guide

**If robot overshoots (gets too close):**
- Increase `APPROACH_TARGET_MM` to 350-400
- Decrease `APPROACH_STEP_CM` to 3-4

**If gripper fails to lift object:**
- Increase `GRASP_SUCCESS_THRESHOLD_MM` to 75-100
- Check gripper strength (mechanical issue)

**If object falls during retreat:**
- Increase `GRASP_SUCCESS_THRESHOLD_MM` (verify grip)
- Decrease `RETREAT_DISTANCE_CM` (don't back up so far)

**If state machine times out:**
- Increase `STATE_TIMEOUT_SEC` to 120.0
- Check inference endpoint latency

---

## Post-Demo

1. **Save results:**
   ```bash
   cp demo_results_*.json ~/demo_results_june_4_2026.json
   ```

2. **Review video:**
   - 9/10 or 10/10: Great! Done.
   - 8/10: Good. Review failed trial and make note for Phase C.
   - <8/10: Debug failure mode and iterate.

3. **Document findings:**
   - What worked well?
   - What failed and why?
   - What parameters worked best?
   - Save in DECISIONS.md for next session.

---

## Quick Reference

**Start demo:**
```bash
ssh jetson@10.0.0.193
cd ~/porch-patrol
python3 control_ui.py &  # Start Flask
sleep 3
python3 run_autonomy.py --trials 10 --log results.json
```

**Check status:**
```bash
curl http://10.0.0.193:5002/api/state | python3 -m json.tool
```

**View logs:**
```bash
tail -f ~/porch-patrol/access.log
```

**Emergency stop:**
```bash
pkill -9 python3
```

---

**Good luck! You've got this. 🚀**
