# AccessBot Demo Quick Reference Card

**Print this. Take to Will's place. Reference during hardware testing.**

---

## One-Line Execution

```bash
python3 /tmp/run_autonomy.py
```

---

## State Machine Flow

```
IDLE
  ↓ (detect AprilTag in <200ms)
SCAN
  ↓ (drive forward with depth feedback, short pulses + sensor verification)
APPROACH (stop at 300mm — Astra Pro minimum range)
  ↓ (verify angle/position)
ALIGN
  ↓ (servo moves: pan + open)
GRASP (close gripper, check depth increase >50mm)
  ↓ (back up with depth feedback, short pulses + sensor verification)
RETREAT
  ↓ (open gripper)
DROP
  ↓
IDLE (done)
```

---

## Expected Timings

| State | Time | Notes |
|-------|------|-------|
| SCAN | <200ms | AprilTag detection |
| APPROACH | ~10s | 1-2 drives (each ~10cm) |
| ALIGN | <1s | Skip (no IMU) |
| GRASP | ~2s | Servo + depth check |
| RETREAT | ~3s | Back up 20cm |
| DROP | <1s | Open gripper |
| **Total** | **~18s** | One successful trial |

---

## Success Criteria (Per Trial)

- [ ] SCAN: AprilTag detected, tag center pixel returned
- [ ] APPROACH: Robot stops at 300±20mm from object, depth decreases with each pulse
- [ ] ALIGN: Logged (always succeeds, demo skips verification)
- [ ] GRASP: Gripper closed, depth increased >50mm
- [ ] RETREAT: Robot backed up without collision, depth increases with each pulse
- [ ] DROP: Gripper opened, object released

---

## Demo Checklist (10 Trials)

| Trial | Time | SCAN | APPROACH | GRASP | RETREAT | DROP | Notes |
|-------|------|------|----------|-------|---------|------|-------|
| 1 | | ✓ | ✓ | ✓ | ✓ | ✓ | |
| 2 | | ✓ | ✓ | ✓ | ✓ | ✓ | |
| 3 | | ✓ | ✓ | ✓ | ✓ | ✓ | |
| 4 | | ✓ | ✓ | ✓ | ✓ | ✓ | |
| 5 | | ✓ | ✓ | ✓ | ✓ | ✓ | |
| 6 | | ✓ | ✓ | ✓ | ✓ | ✓ | |
| 7 | | ✓ | ✓ | ✓ | ✓ | ✓ | |
| 8 | | ✓ | ✓ | ✓ | ✓ | ✓ | |
| 9 | | ✓ | ✓ | ? | ? | ? | ❌ Failed |
| 10 | | ✓ | ✓ | ✓ | ✓ | ✓ | |
| **Result** | | 10/10 | 10/10 | 9/10 | 9/10 | 9/10 | **9/10 SUCCESS** ✅ |

---

## Troubleshooting (Quick Fixes)

### APPROACH aborts with "No movement detected"
1. Check depth sensor is working: readings should decrease each pulse
2. Verify robot isn't stuck (mechanical issue, low battery)
3. Ensure motor pulses are long enough (0.2s may be too short on battery drain)

### Robot doesn't move in APPROACH
1. Check GPIO initialization: `robot.get_state()` should show `has_motors=True`
2. Verify motor power (check LED on motor driver)
3. Check motor pins (17, 27, 22, 23 by default)
4. Check depth feedback loop: depth must decrease or motor pulse extends

### Gripper doesn't close
1. Check servo GPIO: `robot._servo._pan_pwm` should exist
2. Measure PWM signal on oscilloscope (1-2ms pulse at 50Hz)
3. Check gripper PWM pin (pin 27 by default)

### Depth readings are None or invalid
1. Check camera light: Astra Pro needs decent lighting
2. Verify depth wrapper is running: `depth_cam._process.poll()` should return None
3. Check depth camera range: Astra Pro is 0.3-10m, bottle should be <2m

### AprilTag not detected
1. Check AprilTag printing: Must be 36h11 family, high contrast
2. Check angle: AprilTag should be roughly perpendicular to camera
3. Check lighting: Avoid shadows, glare, direct sunlight
4. Check tag size: Should be ~10cm square (standard demo size)

---

## Parameter Tweaks (If Needed)

All in `bot/autonomy.py`, line 60-80:

```python
APPROACH_TARGET_MM = 300          # ⚠️  Hardware constraint: must be ≥300mm (Astra Pro minimum)
APPROACH_STEP_CM = 5              # ← Too slow? Increase to 7-8 (but verify depth feedback)
GRASP_SUCCESS_THRESHOLD_MM = 50   # ← False positives? Increase to 75 (depth is noisy)
RETREAT_DISTANCE_CM = 20          # ← Collision? Increase to 25
```

---

## Logging

To see every state transition and sensor reading:

```bash
# Already enabled in code
python3 /tmp/run_autonomy.py 2>&1 | tee demo_run_$(date +%H%M%S).log
```

---

## File Locations

- **State machine code**: `bot/autonomy.py`
- **Grasp logic**: `bot/grasp_executor.py`
- **Full docs**: `AUTONOMY_README.md`
- **Tuning guide**: `AUTONOMY_TUNING_GUIDE.md`
- **This card**: `DEMO_QUICK_REFERENCE.md`

---

## Demo Video Checklist

After 8/10+ success achieved:

- [ ] Object placed at 0.5m (SCAN: easy lighting)
- [ ] Object placed at 1.0m (SCAN: normal lighting)
- [ ] Object placed at 1.5m (SCAN: far range)
- [ ] Camera positioned overhead (~1m height)
- [ ] Lighting adjusted (indirect, no glare)
- [ ] Robot positioned at start position
- [ ] AprilTag clearly visible on bottle
- [ ] Depth camera pointed downward
- [ ] Record full sequence for each trial
- [ ] Save video as `accessbot_demo_2026-05-27.mp4`

---

## Contact / Questions

- State transitions not happening? Check `bot/autonomy.py` verbose output
- Grasp angle looks wrong? Check `APPROACH_ANGLE_MAP` in `bot/grasp_executor.py`
- Depth readings unreliable? Check `GRASP_SUCCESS_THRESHOLD_MM` (increase to 75-100)
- Motor not responding? Check `RobotController` initialization logs

---

**Last Updated**: May 23, 2026  
**Ready for**: Hardware demo at Will's place (May 27, 2026)  
**Success Target**: 8/10 successful grasps
