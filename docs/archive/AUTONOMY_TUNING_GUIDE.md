# Autonomy Tuning Guide

Adjust these parameters in `bot/autonomy.py` based on real hardware testing.

## Distance & Position Parameters

### APPROACH_TARGET_MM (default: 300) — HARDWARE CONSTRAINT

⚠️ **CRITICAL**: Must be ≥300mm. Astra Pro depth sensor has physical minimum sensing range of 300mm.

Distance at which to stop approaching the object (mm).

- **Minimum**: 300mm (Astra Pro hardware limit)
- **Too close** (300-320mm): Gripper may contact object during approach, collision risk
- **Optimal**: 300-350mm (sensor minimum + gripper reach + safety margin)
- **Too far** (>400mm): Gripper may not reach object effectively

```python
APPROACH_TARGET_MM = 300  # ← Hardware minimum: 300mm (Astra Pro range limit)
```

**Test**: Place object on ground, run APPROACH state, verify:
1. Depth sensor readings are always ≥300mm (no invalid reads)
2. Motor stops when depth reaches target
3. Gripper can comfortably close on object without pre-contact

---

### APPROACH_STEP_CM (default: 5)
Target motor pulse distance in APPROACH state (cm). Note: Actual distance per pulse is controlled by depth feedback, not pre-set timing.

- **Too small** (3cm): Many motor pulses, slow sequence, increased latency
- **Too large** (10cm): Risk of overshooting target distance, may not have time to stop
- **Tuning**: 5cm is safe default. Motor pulses (~0.2s) will move ~5-7cm depending on battery/load.

```python
APPROACH_STEP_CM = 5  # ← Distance per motor pulse (depth feedback controls actual movement)
```

**Control Strategy**: 
- APPROACH uses short motor pulses (0.2s) + immediate depth feedback
- Depth MUST decrease after each pulse, or motor aborts (stall/collision detection)
- Actual distance per pulse depends on: battery voltage, motor load, surface friction
- Depth sensor reading is the only reliable measurement of movement

**Test**: 
1. Run APPROACH state with verbose logging
2. Verify depth decreases ~50-75mm per pulse (will vary by hardware)
3. If depth doesn't decrease → ERROR state (motor/sensor problem)

---

### ALIGN_ANGLE_TOLERANCE (default: 10.0)
Angle tolerance before proceeding to grasp (degrees, ±).

- **Too small** (5°): Robot waits forever for perfect alignment, never achieves ±5°
- **Too large** (20°): Servo might approach at unsafe angle, gripper misses
- **Tuning**: Demo skips angle verification (no IMU), so this is unused. Keep at 10°.

```python
ALIGN_ANGLE_TOLERANCE = 10.0  # ← Not used in demo
```

---

### ALIGN_POSITION_TOLERANCE_CM (default: 2.0)
Position error tolerance before grasping (cm, ±).

- **Too small** (<1cm): Over-precise, may never achieve exact centering
- **Too large** (>5cm): Servo approach angle becomes wrong, gripper misses
- **Tuning**: Demo doesn't verify position (no encoders), so unused. Keep at 2.0cm.

```python
ALIGN_POSITION_TOLERANCE_CM = 2.0  # ← Not used in demo
```

---

### GRASP_SUCCESS_THRESHOLD_MM (default: 50)
Minimum depth increase to detect successful grasp (mm).

- **Too small** (20mm): False positives (noise in depth sensor triggers success)
- **Too large** (100mm): Grasp success rarely detected, loses confidence
- **Tuning**: 50mm = ~2 inches of object lift. Prescription bottle is ~5cm tall, so 50mm is reasonable.

```python
GRASP_SUCCESS_THRESHOLD_MM = 50  # ← Adjust for object size
```

**Test**: Close gripper on object. Measure depth before and after. Adjust threshold to be ~half the lift distance.

---

### RETREAT_DISTANCE_CM (default: 20)
Target backward travel distance after grasping (cm). Note: Actual distance is controlled by depth feedback, not pre-set timing.

- **Too small** (<10cm): Robot may not clear the drop zone, object placed too close
- **Too large** (>30cm): Takes too long, overly conservative
- **Tuning**: 20cm is safe default. Motor pulses (~0.3s) will move ~10-20cm depending on battery/load.

```python
RETREAT_DISTANCE_CM = 20  # ← Distance to back up (depth feedback controls actual movement)
```

**Control Strategy**:
- RETREAT uses short motor pulses backward (0.3s) + immediate depth feedback
- Depth MUST increase after each pulse, or motor aborts (stall/collision detection)
- Actual distance per pulse depends on: battery voltage, motor load, surface friction
- Depth sensor reading accumulates to track total retreat distance

**Test**:
1. Run RETREAT state with verbose logging
2. Verify depth increases ~20-40mm per backward pulse (will vary by hardware)
3. Verify total retreat ≥ target distance before DROP state
4. If depth doesn't increase → ERROR state (motor/sensor problem)

---

## Timing Parameters

### MOTOR_STOP_TIME (default: 0.5)
Time to wait after stopping motor, before reading sensors (seconds).

- **Too small** (<0.2s): Motor still coasting, depth/odometry reading is unreliable
- **Too large** (>1.0s): Sequence slows down unnecessarily
- **Tuning**: 0.5s allows motor to settle, depth sensor to stabilize.

```python
MOTOR_STOP_TIME = 0.5  # ← Adjust for motor inertia
```

---

### SERVO_SETTLE_TIME (default: 0.3)
Time to wait after servo command, before proceeding (seconds).

- **Too small** (<0.1s): Servo still moving, gripper not at target position
- **Too large** (>0.5s): Sequence slows down
- **Tuning**: MG996R servos reach position in 0.2-0.3s. Keep at 0.3s.

```python
SERVO_SETTLE_TIME = 0.3  # ← MG996R spec, don't change
```

---

## Speed Parameters (In State Methods)

### Motor speed during movement (APPROACH, RETREAT states)
Currently hardcoded as `0.3` (30% speed).

```python
# In _step_approach:
self.robot.move_forward(speed=0.3)  # ← Adjust here for faster/slower approach

# In _step_retreat:
self.robot.move_backward(speed=0.3)  # ← Adjust here
```

- **Too slow** (0.2): Takes forever, demo looks sluggish
- **Too fast** (0.7): Overshoots, collision risk, unreliable AprilTag re-detection
- **Tuning**: 0.3-0.5 is safe. Test on hardware to find optimal balance.

---

## Depth Sensor Parameters

### Center pixel depth (for range measurement)
```python
# In read_sensors():
reading.depth_center_mm = float(reading.depth_frame.depth_map[h // 2, w // 2])
```

This assumes the object is centered in the image. If object is off-center:
- **Alternative**: Sample depth at AprilTag center instead of image center
  ```python
  tag_x = int(self.scan_result.image_center_pixel_x or w // 2)
  tag_y = int(self.scan_result.image_center_pixel_y or h // 2)
  reading.depth_center_mm = float(reading.depth_frame.depth_map[tag_y, tag_x])
  ```

---

## Inference Parameters

### AprilTag confidence threshold
Currently checks `scan_result.confidence > 0.5`. If too many false positives:

```python
# In _step_scan, after AprilTag detection:
if reading.apriltag_confidence < 0.6:  # ← Increase from 0.5 to 0.6
    self._log("❌ AprilTag confidence too low")
    self._enter_state(AutonomyState.ERROR)
    return
```

---

## Grasp Point & Angle Parameters

### Grasp point pixel offset
Currently defaults to AprilTag center. To offset:

```python
# In grasp_executor.py, parse_grasp_point():
x = int(apriltag_center_pixel_x) + 0  # ← Add offset (e.g., +20 pixels right)
y = int(apriltag_center_pixel_y) + 0  # ← Add offset (e.g., +30 pixels down)
return (x, y)
```

---

### Approach angle mapping
Edit the `APPROACH_ANGLE_MAP` in `bot/grasp_executor.py`:

```python
APPROACH_ANGLE_MAP = {
    "front-on": 0.0,
    "front-on, slightly angled right": 20.0,
    # ← Add more mappings as Molmo outputs new descriptions
}
```

Log unrecognized angles and add them to the map after testing.

---

## Tuning Workflow

### Phase 0: Laptop Validation (No Hardware)
1. **Run end-to-end mock test** — `python3 scripts/test_autonomy_mock.py`
   - Verifies all states execute in sequence
   - Checks depth-feedback logic (movement detection, grasp success)
   - Should complete with ✓ SEQUENCE COMPLETED SUCCESSFULLY
2. **Run logic tests** — `python3 scripts/test_autonomy_local.py`
   - Validates angle parsing, grasp point conversion, success detection

### Phase 1: Jetson Hardware Testing
1. **Deploy state machine** to Jetson Orin Nano
2. **Verify hardware availability**:
   - `robot.get_state()` should show `has_motors=True, has_servo=True`
   - `depth_camera._backend` should be non-None (camera initialized)
3. **Place object at 0.5m distance**
4. **Run full sequence 10 times**, collect metrics:
   - Detection latency (SCAN state time)
   - Approach distance accuracy (should stop near 300±20mm)
   - Movement verification (depth must decrease in APPROACH, increase in RETREAT)
   - Grasp success rate (should be ≥80%)
   - Sequence total time (target <60 seconds per trial)
5. **Adjust parameters** based on failure modes
6. **Re-test**, iterate until 8/10+ success rate achieved

---

## Common Failure Modes & Fixes

| Symptom | Likely Cause | Fix |
|---------|------------|-----|
| Stops too close (collision) | APPROACH_TARGET_MM too small | Increase to 180-200mm |
| Stops too far (gripper can't reach) | APPROACH_TARGET_MM too large | Decrease to 100-150mm |
| Re-detection fails (tag lost in frame) | APPROACH_STEP_CM too large | Reduce to 5-8cm |
| Sequence is slow | MOTOR_STOP_TIME or SERVO_SETTLE_TIME too large | Reduce timings by 0.1s |
| Grasp success never detected | GRASP_SUCCESS_THRESHOLD_MM too large | Reduce to 25-30mm |
| Noisy depth, success randomly triggered | GRASP_SUCCESS_THRESHOLD_MM too small | Increase to 50-100mm |
| Robot overshoots during retreat | RETREAT_DISTANCE_CM too large | Reduce by 5-10cm |
| Gripper misses object | Approach angle wrong or offset needed | Update APPROACH_ANGLE_MAP or parse_grasp_point offset |

---

## Validation Checklist

- [ ] APPROACH stops within ±10mm of target (measure 3 times)
- [ ] APPROACH re-detection keeps tag in frame (visual inspection)
- [ ] GRASP depth increase is >50mm when object is lifted
- [ ] GRASP depth is stable (<±5mm noise) when reading
- [ ] RETREAT doesn't cause collision (visual inspection)
- [ ] Full sequence completes in <60 seconds (time it)
- [ ] 8/10 trials are successful (run 10x, measure)

---

## Logging

Enable verbose output in state machine initialization:

```python
sm = AutonomyStateMachine(..., verbose=True)
```

This prints all state transitions and sensor readings. Useful for:
- Timing profile (how long each state takes)
- Sensor values (depth, pixel coordinates)
- Error messages (why states failed)

For production, redirect output to log file:

```bash
python3 /tmp/run_autonomy.py 2>&1 | tee autonomy_run_$(date +%Y%m%d_%H%M%S).log
```
